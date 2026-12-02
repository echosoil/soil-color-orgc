#!/usr/bin/env python3
"""Evaluate matched descriptor uncertainty on verified prior evidence."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.descriptor_comparison import common_cohort, indexed, LAB
from soil_color_orgc.descriptor_uncertainty import evaluate_descriptor_uncertainty
from soil_color_orgc.soil_descriptor_audit import FIELDS


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("features-dir","models-dir","descriptors-dir","comparison-dir","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    os.umask(0o077)
    if args.out.exists():
        parser.error("Choose a fresh output directory")
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip():
        parser.error("Use a clean tracked checkout")
    records,fh=read_json(args.features_dir/"paired-features.local.json")
    fs,fsh=read_json(args.features_dir/"expanded-feature-summary.json")
    models,mh=read_json(args.models_dir/"model-comparison-summary.json")
    predictions,ph=read_json(args.models_dir/"model-predictions.local.json")
    audit,ah=read_json(args.descriptors_dir/"descriptor-audit-summary.json")
    matches,dh=read_json(args.descriptors_dir/"descriptor-matches.local.json")
    if (fs.get("features_sha256")!=fh or models["features_sha256"]!=fh
            or models.get("predictions_sha256")!=ph or audit["features_sha256"]!=fh
            or audit["feature_summary_sha256"]!=fsh or audit["matches_sha256"]!=dh
            or audit["resolution_provenance_sha256"]!=fs["resolution_provenance_sha256"]
            or audit["resolution_summary_sha256"]!=fs["resolution_summary_sha256"]
            or fs["status"]!="feature_extraction_completed"
            or models["all_raw"]["status"]!="exploratory_nested_cv_completed"
            or audit["status"]!="descriptor_audit_completed"
            or audit["source_columns"]!=["sample_id",*FIELDS]
            or audit["target"]!="orgC_lab" or audit["citizen_som_used"] is not False
            or not (fs["cohorts"]["all_raw"]["n"]==models["all_raw"]["n"]==audit["n"]
                    ==len(matches)==len(predictions["all_raw"]))):
        raise ValueError("Feature/model/descriptor evidence mismatch; use exact matching successful runs")
    expected=audit["cohorts"]["both_available"]["n"]
    actual=sum(all(r[f] is not None for f in FIELDS) for r in matches)
    if actual!=expected:
        raise ValueError("Complete descriptor cohort count mismatch")
    comparison,ch=read_json(args.comparison_dir/"descriptor-comparison-summary.json")
    previous,prevh=read_json(args.comparison_dir/"descriptor-predictions.local.json")
    if (comparison["status"]!="exploratory_descriptor_nested_cv_completed"
            or comparison["predictions_sha256"]!=prevh
            or comparison["features_sha256"]!=fh or comparison["feature_summary_sha256"]!=fsh
            or comparison["model_summary_sha256"]!=mh or comparison["prior_predictions_sha256"]!=ph
            or comparison["descriptor_audit_sha256"]!=ah or comparison["descriptor_matches_sha256"]!=dh
            or comparison["samples_csv_sha256"]!=audit["samples_csv_sha256"]
            or comparison["citizen_som_used"] is not False or comparison["n"]!=expected):
        raise ValueError("Prior ablation evidence mismatch")
    common=common_cohort(records,matches,predictions["all_raw"])
    old=indexed(previous)
    if set(old)!={r["sample_id"] for r in common} or any(
        any(old[r["sample_id"]][k]!=r[k] for k in ("group_id","fold","orgC_lab","image_source",*LAB,*FIELDS))
        for r in common):
        raise ValueError("Prior ablation cohort metadata mismatch")
    print(f"Evaluating {actual} complete samples with disjoint calibration groups",flush=True)
    summary,private=evaluate_descriptor_uncertainty(records,matches,predictions["all_raw"])
    if summary["n"]!=expected:
        raise ValueError("Evaluated cohort count mismatch")
    summary.update({"code_revision":revision,"features_sha256":fh,"feature_summary_sha256":fsh,
                    "model_summary_sha256":mh,"prior_predictions_sha256":ph,
                    "descriptor_audit_sha256":ah,"descriptor_matches_sha256":dh,
                    "descriptor_comparison_sha256":ch,"descriptor_comparison_predictions_sha256":prevh,
                    "samples_csv_sha256":audit["samples_csv_sha256"],
                    "resolution_provenance_sha256":audit["resolution_provenance_sha256"],
                    "reference_sha256":fs["reference_sha256"],"method_version":fs["method_version"],
                    "versions":{k:importlib.metadata.version(k) for k in ("numpy","pandas","scikit-learn")}})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    payload=(json.dumps(private,indent=2,allow_nan=False)+"\n").encode()
    (args.out/"descriptor-uncertainty-predictions.local.json").write_bytes(payload)
    summary["predictions_sha256"]=hashlib.sha256(payload).hexdigest()
    (args.out/"descriptor-uncertainty-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,m in summary["models"].items():
        print(name,"MAE",round(m["point_metrics"]["mae_pct_points"],4))
        for method,levels in m["intervals"].items():
            for level,v in levels.items():
                print(f"  {method:20} {level:>4} coverage={v['coverage']:.3f} width={v['mean_width_pp']:.3f} misses={v['below_interval_n']}/{v['above_interval_n']}")
    print("Aggregate evidence:",args.out/"descriptor-uncertainty-summary.json")


if __name__=="__main__":
    main()
