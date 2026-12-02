"""Matched complete-case SOC ablation: raw Lab and audited physical descriptors only."""
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import make_scorer
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, PolynomialFeatures, StandardScaler

from .model_comparison import clipped_mae, diagnostics, usable_raw
from .soil_descriptor_audit import FIELDS, normalize

LAB=("L","a","b")
STRUCTURE,TEXTURE=FIELDS
MODES={
    "texture":(TEXTURE,),
    "structure":(STRUCTURE,),
    "texture_structure":(TEXTURE,STRUCTURE),
    "lab":LAB,
    "lab_texture":(*LAB,TEXTURE),
    "lab_structure":(*LAB,STRUCTURE),
    "lab_texture_structure":(*LAB,TEXTURE,STRUCTURE),
}
FAMILIES=("ridge","log_ridge")
ALPHAS=(.1,1,10,100)


def candidate(columns, family):
    """Polynomial expansion only on Lab; categorical effects remain additive."""
    if family not in FAMILIES:
        raise ValueError("Unknown model family")
    transforms=[]
    has_lab=all(c in columns for c in LAB)
    categorical=[c for c in FIELDS if c in columns]
    if has_lab:
        transforms.append(("lab",Pipeline([
            ("polynomial",PolynomialFeatures(include_bias=False)),
            ("scale",StandardScaler()),
        ]),list(LAB)))
    if categorical:
        # Keep binary indicators unscaled, so rare levels are not amplified.
        transforms.append(("categories",OneHotEncoder(handle_unknown="ignore",sparse_output=False),
                           categorical))
    if not transforms:
        raise ValueError("No predictors")
    estimator=Pipeline([("features",ColumnTransformer(transforms,remainder="drop")),
                        ("ridge",Ridge())])
    grid={"ridge__alpha":list(ALPHAS)}
    if has_lab:
        grid["features__lab__polynomial__degree"]=[1,2]
    if family=="log_ridge":
        estimator=TransformedTargetRegressor(regressor=estimator,func=np.log1p,inverse_func=np.expm1)
        grid={"regressor__"+k:v for k,v in grid.items()}
    return estimator,grid


def indexed(rows):
    by_id={r["sample_id"]:r for r in rows}
    if len(by_id)!=len(rows):
        raise ValueError("Duplicate sample identity")
    return by_id


def common_cohort(records,matches,prior_rows):
    """Validate all identities and groups before restricting to complete cases."""
    raw=[r for r in records if usable_raw(r)]
    original=indexed(raw)
    match=indexed(matches)
    prior=indexed(prior_rows)
    if not raw or set(original)!=set(match) or set(original)!=set(prior):
        raise ValueError("Raw feature, descriptor and prior fold cohorts differ")
    hashes=[r.get("image_sha256") for r in raw]
    originals=[r.get("original_image_sha256",r.get("image_sha256")) for r in raw]
    if any(not h for h in hashes+originals) or len(set(hashes))!=len(hashes) or len(set(originals))!=len(originals):
        raise ValueError("Missing or duplicate image hash")
    group_folds={}
    common=[]
    for ident,r in original.items():
        d,p=match[ident],prior[ident]
        y=float(r["orgC_lab"])
        lab=np.asarray(r["raw"]["lab"],dtype=float)
        if (not r.get("group_id") or not np.isfinite(y) or not 0<=y<=100
                or lab.shape!=(3,) or not np.isfinite(lab).all()
                or r["raw"].get("method_version")!="soil-colour-v2-preview"
                or r["image_source"] not in {"with_gray","without_gray"}
                or any(q["group_id"]!=r["group_id"] or float(q["orgC_lab"])!=y for q in (d,p))
                or d["image_source"]!=r["image_source"]
                or type(p["fold"]) is not int or not 1<=p["fold"]<=5):
            raise ValueError("Sample identity, group, target, feature or fold mismatch")
        if group_folds.setdefault(r["group_id"],p["fold"])!=p["fold"]:
            raise ValueError("Group leakage across outer folds")
        for field in FIELDS:
            value=d[field]
            status=d["field_status"][field]
            if ((status=="available")!=(value is not None)
                    or status not in {"available","missing","conflict","unmatched"}
                    or (value is not None and (not isinstance(value,str) or normalize(value)!=value))):
                raise ValueError("Descriptor availability or normalization mismatch")
        if all(d[f] is not None for f in FIELDS):
            if not d["matched_ids"] or d["match_status"] not in {
                "exact_full","exact_bare","exact_full_plus_approved_bare",
                "approved_bare_alias","operator_approved_unique_full_for_bare"}:
                raise ValueError("Complete descriptors lack approved identity match")
            common.append({"sample_id":ident,"group_id":r["group_id"],"orgC_lab":y,
                           "fold":p["fold"],"image_source":r["image_source"],
                           **dict(zip(LAB,lab.tolist())),**{f:d[f] for f in FIELDS}})
    return common


def paired(y,p,b):
    diff=np.abs(p-y)-np.abs(b-y)
    tol=1e-6
    base=float(np.mean(np.abs(b-y)))
    return {"n":len(y),"mae_difference_pp":float(diff.mean()),
            "mae_reduction_pct":float(-100*diff.mean()/base) if base>0 else None,
            "wins":int((diff<-tol).sum()),"ties":int((np.abs(diff)<=tol).sum()),
            "losses":int((diff>tol).sum())}


def evaluate_descriptors(records,matches,prior_rows):
    common=common_cohort(records,matches,prior_rows)
    n=len(common)
    if n<20:
        raise ValueError("At least 20 complete observations required")
    # Explicit feature allowlist; no identifier, outcome, citizen SOM or metadata in X.
    x=pd.DataFrame([{k:r[k] for k in (*LAB,*FIELDS)} for r in common])
    y=np.asarray([r["orgC_lab"] for r in common])
    groups=np.asarray([r["group_id"] for r in common])
    folds=np.asarray([r["fold"] for r in common])
    sources=np.asarray([r["image_source"] for r in common])
    if set(folds)!={1,2,3,4,5} or np.ptp(y)==0:
        raise ValueError("Incomplete outer folds or constant target")
    names=["mean_baseline","median_baseline"]+[m+"_"+f for m in MODES for f in FAMILIES]
    preds={k:np.full(n,np.nan) for k in names}
    choices={k:[] for k in names}
    unseen={field:np.zeros(n,dtype=bool) for field in FIELDS}
    fold_evidence=[]
    scorer=make_scorer(clipped_mae,greater_is_better=False)
    for fold in range(1,6):
        tr,te=np.flatnonzero(folds!=fold),np.flatnonzero(folds==fold)
        if len(tr)<10 or len(set(groups[tr]))<3 or np.ptp(y[tr])==0:
            raise ValueError("Insufficient outer training data")
        if set(groups[tr])&set(groups[te]):
            raise RuntimeError("Outer group leakage")
        inner=list(GroupKFold(n_splits=3).split(x.iloc[tr],y[tr],groups[tr]))
        if any(set(groups[tr[a]])&set(groups[tr[b]]) for a,b in inner):
            raise RuntimeError("Inner group leakage")
        evidence={"fold":fold,"train_n":len(tr),"test_n":len(te),"unseen_levels":{}}
        for field in FIELDS:
            unseen[field][te]=~x.iloc[te][field].isin(x.iloc[tr][field]).to_numpy()
            evidence["unseen_levels"][field]={
                "n":int(unseen[field][te].sum()),
                "levels":sorted(set(x.iloc[te][field])-set(x.iloc[tr][field]))}
        for strategy in ("mean","median"):
            key=strategy+"_baseline"
            model=DummyRegressor(strategy=strategy).fit(x.iloc[tr][["L"]],y[tr])
            preds[key][te]=model.predict(x.iloc[te][["L"]])
        for mode,columns in MODES.items():
            features=x.loc[:,list(columns)]
            for family in FAMILIES:
                key=mode+"_"+family
                estimator,grid=candidate(columns,family)
                search=GridSearchCV(estimator,grid,cv=inner,scoring=scorer,n_jobs=1,error_score="raise")
                search.fit(features.iloc[tr],y[tr])
                pred=search.predict(features.iloc[te])
                if not np.isfinite(pred).all():
                    raise RuntimeError("Nonfinite prediction: "+key)
                preds[key][te]=np.clip(pred,0,100)
                choices[key].append({"fold":fold,"parameters":search.best_params_})
        fold_evidence.append(evidence)
    if any(not np.isfinite(p).all() for p in preds.values()):
        raise RuntimeError("Incomplete outer predictions")
    def subset(y,p,mask):
        return {"n":int(mask.sum()),**(diagnostics(y[mask],p[mask]) if mask.any() else {})}
    metrics={}
    for key,p in preds.items():
        metrics[key]={**diagnostics(y,p),"inner_choices":choices[key],
                      "by_image_source":{s:subset(y,p,sources==s) for s in sorted(set(sources))},
                      "high_soc":{str(t):subset(y,p,y>t) for t in (4,8,15,25)}}
    comparisons={}
    for family in FAMILIES:
        for mode in MODES:
            if mode=="lab":
                continue
            key=mode+"_"+family
            baseline="lab_"+family
            comparisons[key+"_vs_"+baseline]={**paired(y,preds[key],preds[baseline]),
                "high_soc":{str(t):paired(y[y>t],preds[key][y>t],preds[baseline][y>t])
                            for t in (4,8,15,25) if (y>t).any()}}
        for mode in ("texture","structure","texture_structure"):
            key="lab_"+mode+"_"+family
            baseline=mode+"_"+family
            comparisons[key+"_vs_"+baseline]=paired(y,preds[key],preds[baseline])
    summary={"status":"exploratory_descriptor_nested_cv_completed","n":n,
             "source_raw_n":len(matches),"excluded_incomplete_n":len(matches)-n,
             "groups":len(set(groups)),
             "grouping":"sample_level" if all(r["sample_id"]==r["group_id"] for r in common) else "operator_supplied_groups",
             "target":"orgC_lab","unit":"dry_soil_mass_percent","citizen_som_used":False,
             "predictor_combinations":{k:list(v) for k,v in MODES.items()},
             "image_sources":dict(Counter(sources.tolist())),
             "category_counts":{f:dict(Counter(x[f])) for f in FIELDS},
             "fold_sizes":[int((folds==i).sum()) for i in range(1,6)],
             "folds":fold_evidence,"unseen_category_counts":{f:int(v.sum()) for f,v in unseen.items()},
             "models":metrics,"paired_differences":comparisons,
             "limitations":["Previously examined cohort; exploratory model-family comparison, not independent validation.",
                            "Complete-case comparison only; image-only baseline refitted on identical rows and outer folds.",
                            "Shared inner group folds tune clipped MAE; encoders and Lab scaling fitted inside training only.",
                            "Lab polynomial degree 1 or 2; unscaled one-hot categorical effects, no categorical interactions or ordinal assumptions.",
                            "Unseen categories are encoded as all zero for that field and counted; future inference requires explicit fallback policy.",
                            "Citizen SOM and all other canonical CSV fields excluded; physical descriptors must precede laboratory results.",
                            "High-SOC diagnostics use actual laboratory values retrospectively, not as inference-time selectors.",
                            "No uncertainty calibration, model export, classification or deployment."]}
    private=[{**r,"unseen_categories":[f for f in FIELDS if unseen[f][i]],
              "predictions":{k:float(p[i]) for k,p in preds.items()}} for i,r in enumerate(common)]
    return summary,private
