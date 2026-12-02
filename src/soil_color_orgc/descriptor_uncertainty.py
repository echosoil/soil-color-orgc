"""Matched split-conformal evaluation for raw Lab and optional texture only."""
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.metrics import make_scorer
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, GridSearchCV
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from .descriptor_comparison import LAB, TEXTURE, FAMILIES, candidate, common_cohort, paired
from .model_comparison import clipped_mae, diagnostics
from .uncertainty import (LEVELS, K_NEIGHBORS, DOMAIN_LEVEL, conformal_quantile,
                          group_max, interval_metrics, range_masks, scale)

MODES={"lab":LAB,"lab_texture":(*LAB,TEXTURE)}
METHODS=("absolute","prediction_scaled","asymmetric_equal","asymmetric_upper")
MIN_TEXTURE_GROUPS=10


def interval_parameters(y,p,groups,level,method):
    """Fixed tail budgets; group maxima yield group-wise marginal coverage.

    Nonnegative one-sided residuals ensure the interval contains its point.
    An unavailable finite quantile gives a conservative physical endpoint.
    """
    if method in ("absolute","prediction_scaled"):
        q=conformal_quantile(group_max(np.abs(y-p)/scale(p,method),groups),level)
        return {"lower_q":q,"upper_q":q,"lower_tail_alpha":None,"upper_tail_alpha":None}
    if method not in ("asymmetric_equal","asymmetric_upper"):
        raise ValueError("Unknown interval method")
    alpha=1-level
    lower_alpha=alpha*(.75 if method=="asymmetric_upper" else .5)
    upper_alpha=alpha-lower_alpha
    def quantile(residual,budget):
        scores=group_max(np.maximum(0,residual),groups)
        # A finite distribution-free order statistic may not exist at a very
        # small tail budget. Use the full physical endpoint, never interpolate.
        if len(scores)==0:
            raise ValueError("No calibration groups")
        if (len(scores)+1)*(1-budget)>len(scores):
            return None
        return conformal_quantile(scores,1-budget)
    return {"lower_q":quantile(p-y,lower_alpha),"upper_q":quantile(y-p,upper_alpha),
            "lower_tail_alpha":lower_alpha,"upper_tail_alpha":upper_alpha}


def bounds(p,params,method):
    s=scale(p,"prediction_scaled" if method=="prediction_scaled" else "absolute")
    lq,uq=params["lower_q"],params["upper_q"]
    lo=np.zeros_like(p) if lq is None else np.maximum(0,p-lq*s)
    hi=np.full_like(p,100.) if uq is None else np.minimum(100,p+uq*s)
    return lo,hi


def domain(x,texture,groups,train,cal,test):
    """Fit scaler and neighbours only on proper training; no SOC input."""
    scaler=StandardScaler().fit(x[train])
    z=scaler.transform(x)
    nn=NearestNeighbors(n_neighbors=K_NEIGHBORS).fit(z[train])
    def dist(model,idx):
        return model.kneighbors(z[idx],return_distance=True)[0].mean(axis=1)
    global_threshold=conformal_quantile(group_max(dist(nn,cal),groups[cal]),DOMAIN_LEVEL)
    global_dist=dist(nn,test)
    categories=sorted(set(texture[train]))
    support={c:len(set(groups[train][texture[train]==c])) for c in categories}
    local_cal=np.full(len(cal),np.nan)
    local_test=np.full(len(test),np.nan)
    for c,count in support.items():
        if count<MIN_TEXTURE_GROUPS:
            continue
        model=NearestNeighbors(n_neighbors=K_NEIGHBORS).fit(z[train[texture[train]==c]])
        for idx,out in ((cal,local_cal),(test,local_test)):
            mask=texture[idx]==c
            if mask.any():
                out[mask]=dist(model,idx[mask])
    eligible=np.isfinite(local_cal)
    local_scores=group_max(local_cal[eligible],groups[cal][eligible])
    threshold=None
    if len(local_scores)>=19:
        threshold=conformal_quantile(local_scores,DOMAIN_LEVEL)
    # Pooled within-texture threshold, not per-category coverage guarantee.
    states=[]
    for i,c in enumerate(texture[test]):
        if c not in support:
            states.append("unseen_texture")
        elif support[c]<MIN_TEXTURE_GROUPS:
            states.append("low_texture_support")
        elif threshold is None:
            states.append("local_threshold_unavailable")
        elif local_test[i]>threshold:
            states.append("outside_texture_colour_domain")
        else:
            states.append("within_texture_colour_domain")
    return {"global_distance":global_dist,"global_outside":global_dist>global_threshold,
            "texture_distance":local_test,"texture_state":states,
            "texture_support":[support.get(c,0) for c in texture[test]],
            "evidence":{"global_threshold":global_threshold,"texture_threshold":threshold,
                        "texture_training_group_counts":support,
                        "texture_calibration_groups":len(local_scores),
                        "texture_calibration_eligible_n":int(eligible.sum())}}


def evaluate_descriptor_uncertainty(records,matches,prior_rows,*,seed=42):
    common=common_cohort(records,matches,prior_rows)
    n=len(common)
    if n<20:
        raise ValueError("Insufficient complete observations")
    x=pd.DataFrame([{k:r[k] for k in (*LAB,TEXTURE)} for r in common])
    lab=x.loc[:,list(LAB)].to_numpy(dtype=float)
    texture=x[TEXTURE].to_numpy()
    y=np.asarray([r["orgC_lab"] for r in common],dtype=float)
    groups=np.asarray([r["group_id"] for r in common])
    folds=np.asarray([r["fold"] for r in common])
    sources=np.asarray([r["image_source"] for r in common])
    if set(folds)!={1,2,3,4,5} or np.ptp(y)==0:
        raise ValueError("Invalid folds or target")
    names=[m+"_"+f for m in MODES for f in FAMILIES]
    preds={k:np.full(n,np.nan) for k in names}
    intervals={k:{m:{str(l):(np.full(n,np.nan),np.full(n,np.nan))
                      for l in LEVELS} for m in METHODS} for k in names}
    global_dist=np.full(n,np.nan)
    global_outside=np.zeros(n,dtype=bool)
    local_dist=np.full(n,np.nan)
    local_state=np.full(n,"",dtype=object)
    support=np.zeros(n,dtype=int)
    evidence=[]; partitions=[]
    scorer=make_scorer(clipped_mae,greater_is_better=False)
    for fold in range(1,6):
        outer=np.flatnonzero(folds!=fold)
        test=np.flatnonzero(folds==fold)
        tr,ca=next(GroupShuffleSplit(n_splits=1,test_size=.25,random_state=seed+fold)
                   .split(lab[outer],groups=groups[outer]))
        train,cal=outer[tr],outer[ca]
        sets=[set(groups[i]) for i in (train,cal,test)]
        if any(sets[i]&sets[j] for i,j in ((0,1),(0,2),(1,2))):
            raise RuntimeError("Training/calibration/test group leakage")
        if len(train)<10 or len(sets[0])<3 or np.ptp(y[train])==0:
            raise ValueError("Insufficient proper training data")
        conformal_quantile(np.zeros(len(sets[1])),max(LEVELS))
        inner=list(GroupKFold(n_splits=3).split(lab[train],y[train],groups[train]))
        if any(set(groups[train[a]])&set(groups[train[b]]) for a,b in inner):
            raise RuntimeError("Inner group leakage")
        d=domain(lab,texture,groups,train,cal,test)
        global_dist[test]=d["global_distance"]
        global_outside[test]=d["global_outside"]
        local_dist[test]=d["texture_distance"]
        local_state[test]=d["texture_state"]
        support[test]=d["texture_support"]
        info={"fold":fold,"train_n":len(train),"calibration_n":len(cal),"test_n":len(test),
              "train_groups":len(sets[0]),"calibration_groups":len(sets[1]),"test_groups":len(sets[2]),
              "applicability":d["evidence"],"models":{}}
        partitions.append({"fold":fold,**{name+"_sample_ids":[common[i]["sample_id"] for i in idx]
                          for name,idx in (("train",train),("calibration",cal),("test",test))}})
        for mode,columns in MODES.items():
            features=x.loc[:,list(columns)]
            for family in FAMILIES:
                key=mode+"_"+family
                estimator,grid=candidate(columns,family)
                search=GridSearchCV(estimator,grid,cv=inner,scoring=scorer,n_jobs=1,error_score="raise")
                search.fit(features.iloc[train],y[train])
                pc=search.predict(features.iloc[cal])
                pt=search.predict(features.iloc[test])
                if not np.isfinite(pc).all() or not np.isfinite(pt).all():
                    raise RuntimeError("Nonfinite point predictions")
                pc=np.clip(pc,0,100); pt=np.clip(pt,0,100)
                preds[key][test]=pt
                model_info={"parameters":search.best_params_,"test_metrics":diagnostics(y[test],pt),"intervals":{}}
                for method in METHODS:
                    model_info["intervals"][method]={}
                    for level in LEVELS:
                        params=interval_parameters(y[cal],pc,groups[cal],level,method)
                        lo,hi=bounds(pt,params,method)
                        a,b=intervals[key][method][str(level)]
                        a[test]=lo; b[test]=hi
                        model_info["intervals"][method][str(level)]={**params,
                            **interval_metrics(y[test],lo,hi,groups[test])}
                info["models"][key]=model_info
        evidence.append(info)
    if (not np.isfinite(global_dist).all() or any(not s for s in local_state)
            or any(not np.isfinite(p).all() for p in preds.values())
            or any(not np.isfinite(a).all() for m in intervals.values()
                   for levels in m.values() for pair in levels.values() for a in pair)):
        raise RuntimeError("Incomplete outer evaluation")
    extended_outside=global_outside|(local_state!="within_texture_colour_domain")
    models={}
    for key,p in preds.items():
        outside=extended_outside if key.startswith("lab_texture_") else global_outside
        masks={"image_source":{s:sources==s for s in sorted(set(sources))},
               "texture":{s:texture==s for s in sorted(set(texture))},
               "lab_range":dict(range_masks(y)),"predicted_range":dict(range_masks(p)),
               "global_domain":{"within":~global_outside,"outside":global_outside},
               "texture_state":{s:local_state==s for s in sorted(set(local_state))},
               "model_domain":{"within":~outside,"outside":outside}}
        models[key]={"point_metrics":diagnostics(y,p),"intervals":{},
                     "point_metrics_by_model_domain":{s:{"n":int(mask.sum()),
                         "metrics":diagnostics(y[mask],p[mask]) if mask.any() else None}
                         for s,mask in masks["model_domain"].items()}}
        for method,levels in intervals[key].items():
            models[key]["intervals"][method]={}
            for level,(lo,hi) in levels.items():
                models[key]["intervals"][method][level]={"nominal_coverage":float(level),
                    **interval_metrics(y,lo,hi,groups),
                    **{"by_"+name:{label:interval_metrics(y[mask],lo[mask],hi[mask],groups[mask])
                                   for label,mask in block.items()} for name,block in masks.items()}}
    comparisons={}
    for family in FAMILIES:
        basic="lab_"+family; enhanced="lab_texture_"+family
        comparisons[enhanced+"_vs_"+basic]={**paired(y,preds[enhanced],preds[basic]),
            "high_soc":{str(t):paired(y[y>t],preds[enhanced][y>t],preds[basic][y>t])
                        for t in (4,8,15,25) if (y>t).any()}}
    rows=[]
    for i,r in enumerate(common):
        rows.append({"sample_id":r["sample_id"],"group_id":r["group_id"],"fold":r["fold"],
                     "orgC_lab":r["orgC_lab"],"image_source":r["image_source"],TEXTURE:r[TEXTURE],
                     "global_distance":float(global_dist[i]),"global_outside":bool(global_outside[i]),
                     "texture_distance":float(local_dist[i]) if np.isfinite(local_dist[i]) else None,
                     "texture_state":str(local_state[i]),"texture_training_groups":int(support[i]),
                     "extended_outside":bool(extended_outside[i]),
                     "models":{key:{"predicted_soc_pct":float(p[i]),
                         "intervals":{m:{l:[float(lo[i]),float(hi[i])] for l,(lo,hi) in levels.items()}
                                      for m,levels in intervals[key].items()}}
                               for key,p in preds.items()}})
    summary={"status":"exploratory_descriptor_split_conformal_cv_completed","n":n,
             "source_raw_n":len(matches),"groups":len(set(groups)),
             "grouping":"sample_level" if all(r["sample_id"]==r["group_id"] for r in common) else "operator_supplied_groups",
             "target":"orgC_lab","unit":"dry_soil_mass_percent","citizen_som_used":False,
             "structure_used":False,"predictor_combinations":{k:list(v) for k,v in MODES.items()},
             "image_sources":dict(Counter(sources.tolist())),"texture_counts":dict(Counter(texture.tolist())),
             "seed":seed,"calibration_group_fraction":.25,"nominal_levels":list(LEVELS),
             "interval_methods":{"absolute":"symmetric absolute residual",
                 "prediction_scaled":"symmetric residual divided by sqrt(1+prediction)",
                 "asymmetric_equal":"one-sided group-max residuals with equal tail budgets",
                 "asymmetric_upper":"one-sided group-max residuals; lower tail 75%, upper tail 25% of total alpha"},
             "applicability":{"global_outside_n":int(global_outside.sum()),
                  "extended_outside_n":int(extended_outside.sum()),
                  "texture_state_counts":dict(Counter(local_state.tolist())),
                  "minimum_texture_training_groups":MIN_TEXTURE_GROUPS,
                  "neighbors":K_NEIGHBORS,"threshold_level":DOMAIN_LEVEL},
             "folds":evidence,"models":models,"paired_differences":comparisons,
             "limitations":["Previously examined cohort; exploratory selection, no independent validation.",
                "All four models share proper training, calibration and outer test groups; no citizen SOM or structure in model features.",
                "Asymmetric tail allocation fixed before evaluation; group-max one-sided calibration and union bound target marginal simultaneous coverage under group exchangeability.",
                "Unavailable finite one-sided quantiles use the physical endpoint 0 or 100; no extrapolated quantile.",
                "No guarantee of subgroup coverage or coverage conditional on applicability flags.",
                "Texture-specific distance threshold is pooled over supported categories, not fitted per rare category.",
                "Low support threshold of ten training groups is a heuristic; unseen/rare categories and colour flags do not detect all unreliable soils.",
                "All diagnostic laboratory SOC bins retrospective; not inference-time selectors.",
                "Point metrics use smaller training subsets than Phase 4C.6d; matched comparison only.",
                "Full 529-sample basic model needs its own calibration before release; no deployment or fitted artifact."]}
    return summary,{"partitions":partitions,"predictions":rows}
