"""Offline final fit, disjoint calibration, portable artifact and parity verification."""
from collections import Counter
import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.metrics import make_scorer
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, GridSearchCV
from sklearn.preprocessing import StandardScaler

from .descriptor_comparison import LAB,TEXTURE,candidate,common_cohort
from .descriptor_uncertainty import interval_parameters,bounds
from .model_comparison import clipped_mae,diagnostics,usable_raw
from .uncertainty import conformal_quantile,group_max,interval_metrics
from . import frozen_soc as runtime

SEED=42


def canonical(obj):
    return (json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def cohorts(records,matches,prior_rows):
    enhanced=common_cohort(records,matches,prior_rows)
    basic=[{"sample_id":r["sample_id"],"group_id":r["group_id"],"orgC_lab":float(r["orgC_lab"]),
            **dict(zip(LAB,r["raw"]["lab"]))} for r in records if usable_raw(r)]
    if not enhanced or any(r[TEXTURE] not in runtime.TEXTURES for r in enhanced):
        raise ValueError("Texture vocabulary differs from reviewed ECHO categories")
    return {"basic":sorted(basic,key=lambda r:r["sample_id"]),
            "enhanced":sorted(enhanced,key=lambda r:r["sample_id"])}


def partitions(rows):
    groups=np.asarray([r["group_id"] for r in rows])
    tr,ca=next(GroupShuffleSplit(n_splits=1,test_size=.25,random_state=SEED)
               .split(np.zeros(len(rows)),groups=groups))
    train,cal=set(groups[tr]),set(groups[ca])
    if train&cal or train|cal!=set(groups):
        raise RuntimeError("Invalid common partition")
    return train,cal


def domain_artifact(x,groups,texture,train,cal,mode):
    scaler=StandardScaler().fit(x[train])
    z=scaler.transform(x)
    points=z[train]
    def scores(query,reference):
        distances=np.linalg.norm(query[:,None,:]-reference[None,:,:],axis=2)
        return np.sort(distances,axis=1)[:,:runtime.K].mean(axis=1)
    global_scores=scores(z[cal],points)
    threshold=conformal_quantile(group_max(global_scores,groups[cal]),.95)
    d={"mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist(),
       "neighbors":runtime.K,"minimum_texture_groups":runtime.MIN_GROUPS,
       "training_vectors":points.tolist(),"global_threshold":threshold,
       "training_textures":[],"texture_group_counts":{},"texture_threshold":None}
    if mode=="enhanced":
        labels=texture[train]
        support={c:len(set(groups[train][labels==c])) for c in sorted(set(labels))}
        local=np.full(len(cal),np.nan)
        for c,count in support.items():
            mask=texture[cal]==c
            if count>=runtime.MIN_GROUPS and mask.any():
                local[mask]=scores(z[cal][mask],points[labels==c])
        ok=np.isfinite(local)
        local_groups=group_max(local[ok],groups[cal][ok])
        d.update(training_textures=labels.tolist(),texture_group_counts=support,
                 texture_threshold=conformal_quantile(local_groups,.95) if len(local_groups)>=19 else None)
    return d


def fit_one(rows,mode,train_groups,cal_groups,*,reference_sha256,release_id):
    columns=list(LAB) if mode=="basic" else [*LAB,TEXTURE]
    x=pd.DataFrame([{k:r[k] for k in columns} for r in rows])
    y=np.asarray([r["orgC_lab"] for r in rows],dtype=float)
    groups=np.asarray([r["group_id"] for r in rows])
    train=np.flatnonzero(np.isin(groups,list(train_groups)))
    cal=np.flatnonzero(np.isin(groups,list(cal_groups)))
    if len(train)+len(cal)!=len(rows) or set(groups[train])&set(groups[cal]):
        raise ValueError("Partition mismatch")
    if len(train)<10 or len(set(groups[train]))<3 or np.ptp(y[train])==0:
        raise ValueError("Insufficient proper training observations")
    conformal_quantile(np.zeros(len(set(groups[cal]))),.95)
    inner=list(GroupKFold(n_splits=3).split(x.iloc[train],y[train],groups[train]))
    if any(set(groups[train[a]])&set(groups[train[b]]) for a,b in inner):
        raise RuntimeError("Inner group leakage")
    estimator,grid=candidate(tuple(columns),"log_ridge")
    search=GridSearchCV(estimator,grid,cv=inner,
                        scoring=make_scorer(clipped_mae,greater_is_better=False),n_jobs=1,error_score="raise")
    search.fit(x.iloc[train],y[train])
    fitted=search.best_estimator_.regressor_
    transform=fitted.named_steps["features"]
    poly=transform.named_transformers_["lab"].named_steps["polynomial"]
    scaler=transform.named_transformers_["lab"].named_steps["scale"]
    ridge=fitted.named_steps["ridge"]
    cats=transform.named_transformers_["categories"].categories_[0].tolist() if mode=="enhanced" else []
    texture=x[TEXTURE].to_numpy() if mode=="enhanced" else np.full(len(rows),"")
    lab=x.loc[:,list(LAB)].to_numpy(dtype=float)
    # For calibration include every reserved row. Unseen categories cannot be
    # deployed; their zero-indicator calibration scores remain in the marginal pool.
    p=search.predict(x)
    if not np.isfinite(p).all():
        raise ValueError("Nonfinite fitted prediction")
    p=np.clip(p,0,100)
    method=runtime.MODES[mode]
    specs={}
    for key,level,m in (("standard_90",.9,method),("research_95_upper",.95,"asymmetric_upper")):
        specs[key]={"method":m,"nominal_coverage":level,
                    **interval_parameters(y[cal],p[cal],groups[cal],level,m)}
    model={"schema":runtime.SCHEMA,"release_id":release_id,"status":"experimental",
           "mode":mode,"method_version":runtime.METHOD_VERSION,"reference_sha256":reference_sha256,
           "target":"SOC","unit":"dry_soil_mass_percent","som_factor":runtime.SOM_FACTOR,
           "target_transform":"log1p","inverse_transform":"expm1_clipped_0_100",
           "predictors":columns,"regression":{"degree":int(poly.degree),"powers":poly.powers_.tolist(),
              "mean":scaler.mean_.tolist(),"scale":scaler.scale_.tolist(),
              "coefficients":ridge.coef_.tolist(),"intercept":float(ridge.intercept_),
              "alpha":float(ridge.alpha),"categories":cats},
           "intervals":specs,"domain":domain_artifact(lab,groups,texture,train,cal,mode)}
    # Round-trip through JSON before testing the actual portable evaluator.
    model=runtime.validate(json.loads(canonical(model)))
    eligible=[i for i in range(len(rows)) if mode=="basic" or texture[i] in cats]
    actual=np.asarray([runtime.point_prediction(model,lab[i].tolist(),texture[i]) for i in eligible])
    max_delta=float(np.max(np.abs(actual-p[eligible])))
    if not np.allclose(actual,p[eligible],rtol=1e-10,atol=1e-8):
        raise RuntimeError("Portable prediction parity failed")
    for key,spec in specs.items():
        lo,hi=bounds(p[eligible],spec,spec["method"])
        portable=[runtime.interval(model,float(v),key) for v in actual]
        if not (np.allclose(lo,[v["lower_pct"] for v in portable],rtol=1e-10,atol=1e-8)
                and np.allclose(hi,[v["upper_pct"] for v in portable],rtol=1e-10,atol=1e-8)):
            raise RuntimeError("Portable interval parity failed")
    cal_stats={}
    for key,spec in specs.items():
        lo,hi=bounds(p[cal],spec,spec["method"])
        cal_stats[key]=interval_metrics(y[cal],lo,hi,groups[cal])
    evidence={"n":len(rows),"training_n":len(train),"calibration_n":len(cal),
              "training_groups":len(set(groups[train])),"calibration_groups":len(set(groups[cal])),
              "parameters":search.best_params_,"inner_cv_mae_pp":float(-search.best_score_),
              "calibration_point_metrics":diagnostics(y[cal],p[cal]),
              "calibration_interval_metrics_in_sample":cal_stats,
              "portable_parity_n":len(eligible),"portable_parity_max_abs_delta_pp":max_delta,
              "texture_training_counts":dict(Counter(texture[train].tolist())) if cats else {},
              "texture_calibration_counts":dict(Counter(texture[cal].tolist())) if cats else {},
              "calibration_unseen_texture_n":sum(v not in cats for v in texture[cal]) if cats else 0,
              "intervals":specs,
              "domain":{k:v for k,v in model["domain"].items() if k not in ("training_vectors","training_textures")}}
    private={"training_sample_ids":[rows[i]["sample_id"] for i in train],
             "calibration_sample_ids":[rows[i]["sample_id"] for i in cal],
             "training_group_ids":sorted(set(groups[train])),"calibration_group_ids":sorted(set(groups[cal]))}
    return model,evidence,private


def package(records,matches,prior_rows,*,reference_sha256,provenance):
    rows=cohorts(records,matches,prior_rows)
    train,cal=partitions(rows["basic"])
    release_id="soc-v1-experimental-"+hashlib.sha256(canonical({
        "provenance":provenance,"seed":SEED,"schema":runtime.SCHEMA,
        "methods":runtime.MODES})).hexdigest()[:16]
    models={}; summary={}; private={}
    for mode in runtime.MODES:
        models[mode],summary[mode],private[mode]=fit_one(rows[mode],mode,train,cal,
                              reference_sha256=reference_sha256,release_id=release_id)
    if set(private["basic"]["training_group_ids"])&set(private["enhanced"]["calibration_group_ids"]) or set(
            private["enhanced"]["training_group_ids"])&set(private["basic"]["calibration_group_ids"]):
        raise RuntimeError("Cross-model group leakage")
    return models,{"status":"experimental_artifacts_packaged","release_id":release_id,
                   "seed":SEED,"calibration_group_fraction":.25,"provenance":provenance,
                   "citizen_som_used":False,"structure_used":False,"independent_validation":False,
                   "models":summary,"limitations":[
                       "Previously examined cohort; calibration metrics are in-sample, not independent interval validation.",
                       "One common group split; enhanced restricts to complete descriptors for continuity with exploratory cohort.",
                       "No post-calibration refit. Fixed interval policies, no selection on calibration outcomes.",
                       "Routing and applicability strata have no conditional coverage guarantee.",
                       "Artifacts contain standardized training colour vectors and texture labels; private server-side only.",
                       "High-carbon underestimation persists; experimental, not laboratory replacement."]},private
