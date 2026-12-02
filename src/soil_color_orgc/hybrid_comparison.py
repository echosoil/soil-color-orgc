"""Matched-cohort nested regression experiment; no fitted model export."""
from collections import Counter
import math

import numpy as np
from sklearn.metrics import make_scorer
from sklearn.model_selection import GroupKFold, GridSearchCV
from sklearn.dummy import DummyRegressor

from .carbon_units import to_soc_pct, validate_factor
from .model_comparison import candidates, clipped_mae, diagnostics, usable_raw

FAMILIES = {"linear": "linear_Lab_nonnegative",
            "polynomial_ridge": "polynomial_ridge",
            "log_polynomial_ridge": "log_polynomial_ridge"}


def paired_difference(y, prediction, baseline):
    difference = np.abs(prediction-y)-np.abs(baseline-y)
    tolerance = 1e-6
    return {"mae_difference_pp": float(difference.mean()),
            "wins": int((difference < -tolerance).sum()),
            "ties": int((np.abs(difference) <= tolerance).sum()),
            "losses": int((difference > tolerance).sum())}


def evaluate_hybrid(records, common, *, quantity, factors):
    """Reuse the prior OOF outer fold labels; refit all models on common rows.

    The old OOF prediction values are deliberately not used as training inputs.
    Inner folds are shared by all families within each outer fold.
    """
    raw = {r["sample_id"]:r for r in records if usable_raw(r)}
    if len(raw) != sum(usable_raw(r) for r in records):
        raise ValueError("Duplicate raw sample ID")
    ids = [r["sample_id"] for r in common]
    if len(set(ids)) != len(ids) or set(ids)-set(raw):
        raise ValueError("Invalid common cohort identity")
    if len(common) < 20:
        raise ValueError("At least 20 common samples required")
    if quantity not in {"SOC","SOM"}:
        raise ValueError("Explicit citizen quantity required")
    factors = list(dict.fromkeys(validate_factor(f) for f in factors))
    if not factors or (quantity == "SOC" and factors != [1.0]):
        raise ValueError("Invalid conversion scenarios")
    for r in common:
        original = raw[r["sample_id"]]
        if (r["group_id"] != original["group_id"] or not r["group_id"]
                or float(r["orgC_lab"]) != float(original["orgC_lab"])
                or r["image_source"] != original["image_source"]
                or r["citizen_reported_quantity"] != quantity
                or type(r["fold"]) is not int or not 1 <= r["fold"] <= 5):
            raise ValueError("Common row metadata mismatch")
        if original["raw"].get("method_version") != "soil-colour-v2-preview":
            raise ValueError("Unexpected feature method")
        if not math.isclose(float(r["citizen_soc_pct"]),
                            to_soc_pct(r["citizen_reported_pct"],quantity,factors[0]),
                            rel_tol=0,abs_tol=1e-10):
            raise ValueError("Primary citizen conversion mismatch")
    n = len(common)
    y = np.asarray([r["orgC_lab"] for r in common],dtype=float)
    lab = np.asarray([raw[i]["raw"]["lab"] for i in ids],dtype=float)
    groups = np.asarray([r["group_id"] for r in common])
    fold_ids = np.asarray([r["fold"] for r in common])
    sources = np.asarray([r["image_source"] for r in common])
    if (lab.shape != (n,3) or not np.isfinite(lab).all() or not np.isfinite(y).all()
            or np.any((y<0)|(y>100)) or np.ptp(y)==0 or set(fold_ids)!={1,2,3,4,5}):
        raise ValueError("Invalid common features, targets or fold coverage")
    for g in set(groups):
        if len(set(fold_ids[groups==g])) != 1:
            raise ValueError("Group leakage across outer folds")
    splits = []
    for fold in range(1,6):
        tr,te = np.flatnonzero(fold_ids!=fold),np.flatnonzero(fold_ids==fold)
        if len(tr)<10 or len(set(groups[tr]))<3 or np.ptp(y[tr])==0:
            raise ValueError("Insufficient outer training data")
        inner=list(GroupKFold(n_splits=3).split(lab[tr],y[tr],groups[tr]))
        if any(set(groups[tr[a]]) & set(groups[tr[b]]) for a,b in inner):
            raise RuntimeError("Inner group leakage")
        splits.append((tr,te,inner))
    scorer=make_scorer(clipped_mae,greater_is_better=False)
    names=["mean_baseline","median_baseline","citizen_unfitted","heuristic"]
    names += [mode+"_"+family for mode in ("citizen","image","hybrid") for family in FAMILIES]
    scenarios=[]
    private=[]
    for factor in factors:
        cs=np.asarray([to_soc_pct(r["citizen_reported_pct"],quantity,factor) for r in common])
        inputs={"citizen":cs[:,None],"image":lab,"hybrid":np.column_stack((lab,cs))}
        predictions={name:np.full(n,np.nan) for name in names}
        predictions["citizen_unfitted"]=cs.copy()
        predictions["heuristic"]=np.asarray([r["heuristic"] for r in common],dtype=float)
        chosen={name:[] for name in names}
        for fold,(tr,te,inner) in enumerate(splits,1):
            for name,strategy in (("mean_baseline","mean"),("median_baseline","median")):
                model=DummyRegressor(strategy=strategy).fit(lab[tr],y[tr])
                predictions[name][te]=model.predict(lab[te])
            for mode,x in inputs.items():
                for family,original_name in FAMILIES.items():
                    key=mode+"_"+family
                    estimator,grid=candidates()[original_name]
                    if grid:
                        search=GridSearchCV(estimator,grid,cv=inner,scoring=scorer,
                                            n_jobs=1,error_score="raise")
                        search.fit(x[tr],y[tr])
                        estimator=search.best_estimator_
                        chosen[key].append({"fold":fold,"parameters":search.best_params_})
                    else:
                        estimator.fit(x[tr],y[tr])
                    predictions[key][te]=np.clip(estimator.predict(x[te]),0,100)
        if any(not np.isfinite(v).all() for v in predictions.values()):
            raise RuntimeError("Incomplete or nonfinite outer predictions")
        metrics={name:{**diagnostics(y,p),"inner_choices":chosen[name]}
                 for name,p in predictions.items()}
        for name,p in predictions.items():
            metrics[name]["by_image_source"]={}
            for source in sorted(set(sources)):
                mask=sources==source
                metrics[name]["by_image_source"][source]={"n":int(mask.sum()),
                                                         **diagnostics(y[mask],p[mask])}
        comparisons={}
        for family in FAMILIES:
            hybrid="hybrid_"+family
            for baseline in ("image_"+family,"citizen_"+family,"citizen_unfitted"):
                comparisons[hybrid+"_vs_"+baseline]=paired_difference(y,predictions[hybrid],predictions[baseline])
        scenarios.append({"som_to_soc_divisor":factor,"n":n,"models":metrics,
                          "paired_differences":comparisons})
        private.append({"som_to_soc_divisor":factor,"predictions":[
            {"sample_id":r["sample_id"],"group_id":r["group_id"],"fold":r["fold"],
             "orgC_lab":float(y[i]),"image_source":r["image_source"],
             "citizen_reported_pct":r["citizen_reported_pct"],
             "citizen_reported_quantity":quantity,"citizen_soc_pct":float(cs[i]),
             **{name:float(p[i]) for name,p in predictions.items()}}
            for i,r in enumerate(common)]})
    summary={"status":"exploratory_matched_nested_cv_completed","n":n,
             "groups":len(set(groups)),"grouping":"sample_level" if all(i==g for i,g in zip(ids,groups)) else "operator_supplied_groups",
             "image_sources":dict(Counter(sources.tolist())),
             "fold_sizes":[int((fold_ids==i).sum()) for i in range(1,6)],
             "comparison_quantity":"SOC","unit":"dry_soil_mass_percent",
             "citizen_input_quantity":quantity,"primary_som_to_soc_divisor":factors[0],
             "sensitivity_factors":factors,"models":scenarios[0]["models"],
             "paired_differences":scenarios[0]["paired_differences"],"sensitivity":scenarios,
             "limitations":["Previously examined cohort; exploratory model-family comparison, not independent validation.",
                            "All fitted models trained only on common rows within identical outer folds; shared inner group splits tune clipped MAE.",
                            "Existing out-of-fold predictions establish fold membership only, not features or training targets.",
                            "Citizen estimate must be available before laboratory result; source independence assumed, verify collection protocol.",
                            "Conversion factors fixed before experiment; fitted models with scaling can be largely invariant to a constant change of units.",
                            "Concentration bins are retrospective diagnostics, not inference-time selectors.",
                            "No prediction intervals, model export, deployment or classification."]}
    return summary,private
