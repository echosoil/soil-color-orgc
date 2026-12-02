"""Common-cohort comparison of verified citizen values and out-of-fold predictions."""
from collections import Counter
import math

import numpy as np
import pandas as pd

from .model_comparison import usable_raw, diagnostics
from .soc_estimation import estimate_soc
from .carbon_units import to_soc_pct, validate_factor, DEFAULT_SOM_FACTOR, ALTERNATIVE_SOM_FACTOR

MODELS=("raw_polynomial_ridge","raw_log_polynomial_ridge")
TOL=1e-6


def source_key(row):
    return (str(row["source_file"]),str(row["source_sheet"]),
            int(row["row_ordinal_after_blank_row_removal"]))


def citizen_values(provenance,lab):
    """Use only the original audited rows; never select by prediction error."""
    if "orgC_CS" not in lab.columns:
        raise ValueError("No orgC_CS column in the source workbooks")
    lookup={}
    for _,r in lab.iterrows():
        key=(str(r["_lab_source_file"]),str(r["_lab_source_sheet"]),int(r["_lab_row_order"])+1)
        if key in lookup:
            raise ValueError("Duplicate source row locator")
        lookup[key]=r
    result={}
    for p in provenance:
        values=[]
        invalid=False
        for source in p["all_lab_records"]:
            row=lookup.get(source_key(source))
            if row is None or str(row["ID"]).strip()!=source["id"]:
                raise ValueError("Laboratory row identity no longer matches audit")
            original=source["orgC_lab"]
            if original is not None and float(row["orgC_lab"])!=float(original):
                raise ValueError("Laboratory row target no longer matches audit")
            v=row["orgC_CS"]
            if pd.isna(v) or str(v).strip()=="":
                continue
            try:
                x=float(v)
                if not math.isfinite(x) or not 0<=x<=100:
                    raise ValueError
                values.append(x)
            except (TypeError,ValueError):
                invalid=True
        if invalid:
            status="invalid_citizen_estimate"
        elif not values:
            status="missing_citizen_estimate"
        elif max(values)-min(values)>TOL:
            status="conflicting_citizen_estimates"
        else:
            status="eligible"
        if p["sample_id"] in result:
            raise ValueError("Duplicate provenance identity")
        result[p["sample_id"]]={"status":status,"value":values[0] if status=="eligible" else None,
                                 "source_values":values}
    return result


def compare_common(records,predictions,citizens,*,citizen_quantity, som_factor=DEFAULT_SOM_FACTOR, sensitivity_factors=(ALTERNATIVE_SOM_FACTOR,)):
    if citizen_quantity not in {"SOC","SOM"}:
        raise ValueError("Explicit input quantity SOC or SOM required")
    primary=validate_factor(som_factor) if citizen_quantity=="SOM" else 1.0
    factors=list(dict.fromkeys([primary,*[validate_factor(f) for f in sensitivity_factors]])) if citizen_quantity=="SOM" else [1.0]
    raw={r["sample_id"]:r for r in records if usable_raw(r)}
    pred={r["sample_id"]:r for r in predictions}
    if len(pred)!=len(predictions) or len(raw)!=sum(usable_raw(r) for r in records) or set(raw)!=set(pred):
        raise ValueError("OOF prediction cohort differs from raw feature cohort")
    if set(raw)-set(citizens):
        raise ValueError("Missing citizen provenance")
    dispositions=Counter()
    common=[]
    for ident,row in raw.items():
        p=pred[ident]
        if p["group_id"]!=row["group_id"] or float(p["orgC_lab"])!=float(row["orgC_lab"]):
            raise ValueError("OOF identity/group/target mismatch")
        if not isinstance(p["fold"],int) or not 1<=p["fold"]<=5:
            raise ValueError("Invalid outer fold")
        if any(not math.isfinite(float(p[m])) for m in MODELS):
            raise ValueError("Invalid OOF prediction")
        cs=citizens[ident]
        dispositions[cs["status"]]+=1
        if cs["status"]!="eligible":
            continue
        value,method=estimate_soc(row["raw"]["lab"],row["raw"]["munsell"])
        if value is None or not math.isfinite(value):
            raise ValueError("Invalid heuristic estimate")
        common.append({"sample_id":ident,"group_id":row["group_id"],"fold":p["fold"],
                       "orgC_lab":row["orgC_lab"],"image_source":row["image_source"],
                       "citizen_reported_pct":cs["value"],"citizen_reported_quantity":citizen_quantity,
                       "citizen_soc_pct":to_soc_pct(cs["value"],citizen_quantity,primary),
                       "heuristic":value,"heuristic_method":method,
                       **{m:p[m] for m in MODELS}})
    group_folds={}
    for p in predictions:
        group_folds.setdefault(p["group_id"],set()).add(p["fold"])
    if any(len(folds)!=1 for folds in group_folds.values()):
        raise ValueError("OOF groups cross folds")
    summary={"raw_oof_n":len(raw),"common_n":len(common),"citizen_dispositions":dict(dispositions),
             "common_sources":dict(Counter(r["image_source"] for r in common)),
             "heuristic_methods":dict(Counter(r["heuristic_method"] for r in common)),
             "comparison_quantity":"SOC","unit":"dry_soil_mass_percent",
             "citizen_input_quantity":citizen_quantity,"primary_som_to_soc_divisor":primary,
             "sensitivity_factors":factors,"status":"insufficient_common_samples","models":{},
             "sensitivity":[]}
    if len(common)<2:
        return summary,common
    y=np.asarray([r["orgC_lab"] for r in common],dtype=float)
    for factor in factors:
        baseline=np.asarray([to_soc_pct(r["citizen_reported_pct"],citizen_quantity,factor) for r in common])
        scenario={"som_to_soc_divisor":factor,"n":len(common),"models":{"citizen":diagnostics(y,baseline)}}
        for name in ("heuristic",*MODELS):
            x=np.asarray([r[name] for r in common],dtype=float)
            m=diagnostics(y,x)
            diff=np.abs(x-y)-np.abs(baseline-y)
            m["mae_difference_vs_citizen_pp"]=float(diff.mean())
            m["wins_vs_citizen"]=int((diff<-TOL).sum())
            m["ties_vs_citizen"]=int((np.abs(diff)<=TOL).sum())
            m["losses_vs_citizen"]=int((diff>TOL).sum())
            scenario["models"][name]=m
        summary["sensitivity"].append(scenario)
    summary["models"]=summary["sensitivity"][0]["models"]
    summary["status"]="exploratory_common_cohort_completed"
    return summary,common
