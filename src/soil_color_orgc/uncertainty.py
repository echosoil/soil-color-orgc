"""Offline split-conformal evaluation for image-only SOC regression.

No citizen observations, Munsell values or prior predictions enter fitting,
tuning, calibration or applicability. Existing outer fold labels are reused.
"""
from collections import Counter
import math

import numpy as np
from sklearn.metrics import make_scorer
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, GridSearchCV
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from .model_comparison import BINS, candidates, clipped_mae, diagnostics, usable_raw

MODELS=("polynomial_ridge","log_polynomial_ridge")
LEVELS=(.8,.9,.95)
METHODS=("absolute","prediction_scaled")
K_NEIGHBORS=5
DOMAIN_LEVEL=.95


def conformal_quantile(scores, level):
    """Finite-sample split-conformal order statistic (no interpolation)."""
    scores=np.asarray(scores,dtype=float)
    if scores.ndim!=1 or not len(scores) or not np.isfinite(scores).all() or np.any(scores<0):
        raise ValueError("Invalid calibration scores")
    if not 0<level<1:
        raise ValueError("Invalid nominal coverage")
    rank=math.ceil((len(scores)+1)*level)
    if rank>len(scores):
        raise ValueError("Insufficient independent calibration groups for finite interval")
    return float(np.sort(scores)[rank-1])


def group_max(values, groups):
    return np.asarray([np.max(values[groups==g]) for g in np.unique(groups)],dtype=float)


def scale(pred, method):
    # Fixed positive function of prediction alone; never fit to held-out outcomes.
    if method=="absolute":
        return np.ones_like(pred,dtype=float)
    if method=="prediction_scaled":
        return np.sqrt(1+pred)
    raise ValueError("Unknown interval method")


def interval_metrics(y, low, high, groups):
    n=len(y)
    if not n:
        return {"n":0,"groups":0,"coverage":None,"group_coverage":None,
                "mean_width_pp":None,"median_width_pp":None,"p90_width_pp":None,
                "below_interval_n":0,"above_interval_n":0}
    covered=(y>=low)&(y<=high)
    width=high-low
    return {"n":n,"groups":len(np.unique(groups)),"coverage":float(covered.mean()),
            "group_coverage":float(np.mean([covered[groups==g].all() for g in np.unique(groups)])),
            "mean_width_pp":float(width.mean()),"median_width_pp":float(np.median(width)),
            "p90_width_pp":float(np.quantile(width,.9)),
            "below_interval_n":int((y<low).sum()),"above_interval_n":int((y>high).sum())}


def range_masks(values):
    for low,high in BINS:
        yield f"{low}-{high}",(values>=low if low==0 else values>low)&(values<=high)


def summarize_intervals(y,p,groups,sources,flagged,intervals):
    masks={"all":np.ones(len(y),dtype=bool),
           "applicability":{"within":~flagged,"outside":flagged},
           "image_source":{s:sources==s for s in sorted(set(sources))},
           "lab_range":dict(range_masks(y)),
           "predicted_range":dict(range_masks(p))}
    result={}
    for method,levels in intervals.items():
        result[method]={}
        for level,(low,high) in levels.items():
            def stats(mask):
                return interval_metrics(y[mask],low[mask],high[mask],groups[mask])
            result[method][level]={"nominal_coverage":float(level),
                                   **stats(masks["all"]),
                                   **{"by_"+key:{name:stats(mask) for name,mask in block.items()}
                                      for key,block in masks.items() if key!="all"}}
    return result


def evaluate_uncertainty(records, prior_rows, *, seed=42):
    """Fit/tune on proper training groups, calibrate on disjoint groups, test outside."""
    raw=[r for r in records if usable_raw(r)]
    ids=[r["sample_id"] for r in raw]
    prior={r["sample_id"]:r for r in prior_rows}
    if not raw or len(set(ids))!=len(ids) or len(prior)!=len(prior_rows) or set(ids)!=set(prior):
        raise ValueError("Prior outer fold cohort does not match raw feature cohort")
    hashes=[r.get("image_sha256") for r in raw]
    if any(not h for h in hashes) or len(set(hashes))!=len(hashes):
        raise ValueError("Missing or duplicate raw image hash")
    original=[r.get("original_image_sha256",r["image_sha256"]) for r in raw]
    if any(not h for h in original) or len(set(original))!=len(original):
        raise ValueError("Missing or duplicate original image hash")
    for r in raw:
        p=prior[r["sample_id"]]
        if (not r["group_id"] or p["group_id"]!=r["group_id"]
                or float(p["orgC_lab"])!=float(r["orgC_lab"])
                or type(p["fold"]) is not int or not 1<=p["fold"]<=5
                or r["raw"].get("method_version")!="soil-colour-v2-preview"
                or r["image_source"] not in {"with_gray","without_gray"}):
            raise ValueError("Prior row identity, target, fold or method mismatch")
    x=np.asarray([r["raw"]["lab"] for r in raw],dtype=float)
    y=np.asarray([r["orgC_lab"] for r in raw],dtype=float)
    groups=np.asarray([r["group_id"] for r in raw])
    fold_ids=np.asarray([prior[i]["fold"] for i in ids])
    sources=np.asarray([r["image_source"] for r in raw])
    n=len(raw)
    if (x.shape!=(n,3) or not np.isfinite(x).all() or not np.isfinite(y).all()
            or np.any((y<0)|(y>100)) or np.ptp(y)==0 or set(fold_ids)!={1,2,3,4,5}):
        raise ValueError("Invalid input features, targets or outer folds")
    if any(len(set(fold_ids[groups==g]))!=1 for g in np.unique(groups)):
        raise ValueError("Group leakage across outer folds")
    scores=np.full(n,np.nan)
    flagged=np.zeros(n,dtype=bool)
    preds={m:np.full(n,np.nan) for m in MODELS}
    intervals={m:{method:{str(level):(np.full(n,np.nan),np.full(n,np.nan))
                          for level in LEVELS} for method in METHODS} for m in MODELS}
    fold_evidence=[]
    private=[]
    scorer=make_scorer(clipped_mae,greater_is_better=False)
    for fold in range(1,6):
        outer=np.flatnonzero(fold_ids!=fold)
        test=np.flatnonzero(fold_ids==fold)
        # Split by groups using a fixed seed, without looking at outcomes.
        splitter=GroupShuffleSplit(n_splits=1,test_size=.25,random_state=seed+fold)
        tr,ca=next(splitter.split(x[outer],groups=groups[outer]))
        train,cal=outer[tr],outer[ca]
        partitions=[set(groups[i]) for i in (train,cal,test)]
        if any(partitions[i]&partitions[j] for i,j in ((0,1),(0,2),(1,2))):
            raise RuntimeError("Training/calibration/test group leakage")
        if len(train)<10 or len(partitions[0])<3 or np.ptp(y[train])==0:
            raise ValueError("Insufficient proper training data")
        # At 95% finite-sample coverage, at least 19 independent groups are required.
        conformal_quantile(np.zeros(len(partitions[1])),max(LEVELS))
        inner=list(GroupKFold(n_splits=3).split(x[train],y[train],groups[train]))
        if any(set(groups[train[a]])&set(groups[train[b]]) for a,b in inner):
            raise RuntimeError("Inner group leakage")
        scaler=StandardScaler().fit(x[train])
        neighbors=NearestNeighbors(n_neighbors=K_NEIGHBORS).fit(scaler.transform(x[train]))
        def distance(idx):
            return neighbors.kneighbors(scaler.transform(x[idx]),return_distance=True)[0].mean(axis=1)
        cal_distance=distance(cal)
        threshold=conformal_quantile(group_max(cal_distance,groups[cal]),DOMAIN_LEVEL)
        scores[test]=distance(test)
        flagged[test]=scores[test]>threshold
        detail={"fold":fold,"train_n":len(train),"calibration_n":len(cal),"test_n":len(test),
                "train_groups":len(partitions[0]),"calibration_groups":len(partitions[1]),
                "test_groups":len(partitions[2]),"domain_threshold":threshold,"models":{}}
        private.append({"fold":fold,"train_sample_ids":[ids[i] for i in train],
                        "calibration_sample_ids":[ids[i] for i in cal],
                        "test_sample_ids":[ids[i] for i in test]})
        for name in MODELS:
            estimator,grid=candidates()[name]
            search=GridSearchCV(estimator,grid,cv=inner,scoring=scorer,n_jobs=1,error_score="raise")
            search.fit(x[train],y[train])
            pc=np.clip(search.predict(x[cal]),0,100)
            pt=np.clip(search.predict(x[test]),0,100)
            if not np.isfinite(pc).all() or not np.isfinite(pt).all():
                raise RuntimeError("Nonfinite point predictions")
            preds[name][test]=pt
            info={"parameters":search.best_params_,"quantiles":{},"test_metrics":diagnostics(y[test],pt)}
            for method in METHODS:
                residual=np.abs(y[cal]-pc)/scale(pc,method)
                calibration_scores=group_max(residual,groups[cal])
                info["quantiles"][method]={}
                for level in LEVELS:
                    q=conformal_quantile(calibration_scores,level)
                    lower=np.maximum(0,pt-q*scale(pt,method))
                    upper=np.minimum(100,pt+q*scale(pt,method))
                    lo,hi=intervals[name][method][str(level)]
                    lo[test]=lower
                    hi[test]=upper
                    info["quantiles"][method][str(level)]={"q":q,
                        **interval_metrics(y[test],lower,upper,groups[test])}
            detail["models"][name]=info
        fold_evidence.append(detail)
    if (not np.isfinite(scores).all() or any(not np.isfinite(p).all() for p in preds.values())
            or any(not np.isfinite(a).all() for m in intervals.values()
                   for levels in m.values() for pair in levels.values() for a in pair)):
        raise RuntimeError("Incomplete outer evaluation")
    models={}
    for name,p in preds.items():
        models[name]={"point_metrics":diagnostics(y,p),
                      "intervals":summarize_intervals(y,p,groups,sources,flagged,intervals[name]),
                      "applicability":{label:{"n":int(mask.sum()),
                          "point_metrics":diagnostics(y[mask],p[mask]) if mask.any() else None}
                          for label,mask in (("within",~flagged),("outside",flagged))}}
    rows=[]
    for i,r in enumerate(raw):
        rows.append({"sample_id":ids[i],"group_id":r["group_id"],"fold":int(fold_ids[i]),
                     "orgC_lab":float(y[i]),"image_source":r["image_source"],
                     "domain_distance":float(scores[i]),"outside_domain":bool(flagged[i]),
                     "models":{name:{"predicted_soc_pct":float(p[i]),
                         "intervals":{method:{level:[float(lo[i]),float(hi[i])]
                                      for level,(lo,hi) in levels.items()}
                                      for method,levels in intervals[name].items()}}
                               for name,p in preds.items()}})
    summary={"status":"exploratory_split_conformal_cv_completed","n":n,"groups":len(set(groups)),
             "grouping":"sample_level" if all(i==g for i,g in zip(ids,groups)) else "operator_supplied_groups",
             "image_sources":dict(Counter(sources.tolist())),
             "training_predictors":["raw_L","raw_a","raw_b"],"target":"orgC_lab",
             "unit":"dry_soil_mass_percent","citizen_data_used":False,
             "seed":seed,"calibration_group_fraction":.25,"nominal_levels":list(LEVELS),
             "interval_methods":{"absolute":"absolute residual","prediction_scaled":"absolute residual / sqrt(1 + clipped prediction)"},
             "applicability":{"method":"mean 5-nearest-neighbor distance in proper-training standardized Lab",
                              "calibration_level":DOMAIN_LEVEL,"outside_n":int(flagged.sum()),
                              "within_n":int((~flagged).sum()),
                              "distance_median":float(np.median(scores)),
                              "distance_p95":float(np.quantile(scores,.95))},
             "folds":fold_evidence,"models":models,
             "limitations":["Previously examined cohort and model families; no independent external validation.",
                            "Proper training and tuning, interval calibration and outer test groups are disjoint in each fold.",
                            "Calibration uses group maximum scores; coverage is marginal for exchangeable new groups, not guaranteed per concentration or source.",
                            "Pooled outer-fold coverage is descriptive; folds overlap in training and are not independent replicates.",
                            "Distance flag detects unusual colour features, not all unreliable soil or camera conditions.",
                            "Actual laboratory concentration bins are retrospective diagnostics only; never used for inference or interval selection.",
                            "Prediction-scaled residual function fixed in advance; no post-hoc coverage tuning.",
                            "Point metrics use smaller proper training subsets than previous nested CV; not directly comparable.",
                            "No fitted model release, classification or deployment."]}
    return summary,{"partitions":private,"predictions":rows}
