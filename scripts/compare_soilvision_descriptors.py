#!/usr/bin/env python3
"""Compare additive soil-descriptor models on the verified complete-case cohort."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.descriptor_comparison import evaluate_descriptors
from soil_color_orgc.soil_descriptor_audit import FIELDS


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("features-dir","models-dir","descriptors-dir","out"):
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
    print(f"Evaluating {actual} complete samples with matched outer folds",flush=True)
    summary,private=evaluate_descriptors(records,matches,predictions["all_raw"])
    if summary["n"]!=expected:
        raise ValueError("Evaluated cohort count mismatch")
    summary.update({"code_revision":revision,"features_sha256":fh,"feature_summary_sha256":fsh,
                    "model_summary_sha256":mh,"prior_predictions_sha256":ph,
                    "descriptor_audit_sha256":ah,"descriptor_matches_sha256":dh,
                    "samples_csv_sha256":audit["samples_csv_sha256"],
                    "resolution_provenance_sha256":audit["resolution_provenance_sha256"],
                    "reference_sha256":fs["reference_sha256"],"method_version":fs["method_version"],
                    "versions":{k:importlib.metadata.version(k) for k in ("numpy","pandas","scikit-learn")}})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    payload=(json.dumps(private,indent=2,allow_nan=False)+"\n").encode()
    (args.out/"descriptor-predictions.local.json").write_bytes(payload)
    summary["predictions_sha256"]=hashlib.sha256(payload).hexdigest()
    (args.out/"descriptor-comparison-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,m in sorted(summary["models"].items(),key=lambda item:item[1]["mae_pct_points"]):
        print(f"{name:38} MAE={m['mae_pct_points']:.4f} RMSE={m['rmse_pct_points']:.4f} R2={m['r2']:.4f}")
    print("Aggregate evidence:",args.out/"descriptor-comparison-summary.json")


if __name__=="__main__":
    main()
