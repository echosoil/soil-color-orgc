#!/usr/bin/env python3
"""Evaluate image-only SOC uncertainty using verified cached features and fold labels."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.uncertainty import evaluate_uncertainty


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features-dir",type=Path,required=True)
    parser.add_argument("--models-dir",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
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
    if (fs.get("features_sha256")!=fh or models["features_sha256"]!=fh
            or models.get("predictions_sha256")!=ph or fs["status"]!="feature_extraction_completed"
            or models["all_raw"]["status"]!="exploratory_nested_cv_completed"
            or fs["cohorts"]["all_raw"]["n"]!=models["all_raw"]["n"]
            or models["all_raw"]["n"]!=len(predictions["all_raw"])):
        raise ValueError("Feature/model evidence mismatch; use the exact successful recovered run")
    print("Evaluating image-only SOC models with disjoint calibration groups",flush=True)
    summary,private=evaluate_uncertainty(records,predictions["all_raw"])
    summary.update({"code_revision":revision,"features_sha256":fh,"feature_summary_sha256":fsh,
                    "model_summary_sha256":mh,"prior_predictions_sha256":ph,
                    "reference_sha256":fs["reference_sha256"],"method_version":fs["method_version"],
                    "versions":{n:importlib.metadata.version(n) for n in ("numpy","scikit-learn")}})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    payload=(json.dumps(private,indent=2,allow_nan=False)+"\n").encode()
    (args.out/"uncertainty-predictions.local.json").write_bytes(payload)
    summary["predictions_sha256"]=hashlib.sha256(payload).hexdigest()
    (args.out/"uncertainty-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Outside colour domain:",summary["applicability"]["outside_n"],"/",summary["n"])
    for model,block in summary["models"].items():
        print(model,"MAE",round(block["point_metrics"]["mae_pct_points"],4))
        for method,levels in block["intervals"].items():
            for level,m in levels.items():
                print(f"  {method:18} {level:>4} coverage={m['coverage']:.3f} mean width={m['mean_width_pp']:.3f}")
    print("Aggregate evidence:",args.out/"uncertainty-summary.json")


if __name__=="__main__":
    main()
