#!/usr/bin/env python3
"""Verify original evidence and rerun matched-cohort nested hybrid models."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.citizen_benchmark import citizen_values, compare_common
from soil_color_orgc.hybrid_comparison import evaluate_hybrid
from soil_color_orgc.lab_io import resolve_lab_paths,read_lab_workbooks
from soil_color_orgc.validation import file_digest


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("features-dir","models-dir","citizen-dir","resolution-dir","audit-dir","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--lab",nargs="+",required=True)
    args=p.parse_args()
    os.umask(0o077)
    if args.out.exists():
        p.error("Choose a fresh output directory")
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip():
        p.error("Use a clean tracked checkout")
    records,fh=read_json(args.features_dir/"paired-features.local.json")
    fs,_=read_json(args.features_dir/"expanded-feature-summary.json")
    models,mh=read_json(args.models_dir/"model-comparison-summary.json")
    preds,ph=read_json(args.models_dir/"model-predictions.local.json")
    citizen,ch=read_json(args.citizen_dir/"citizen-comparison-summary.json")
    prov,rh=read_json(args.resolution_dir/"resolution-provenance.local.json")
    resolution,sh=read_json(args.resolution_dir/"resolution-summary.json")
    audit,ah=read_json(args.audit_dir/"audit-summary.json")
    if (fs.get("features_sha256",fh)!=fh or models["features_sha256"]!=fh
            or models.get("predictions_sha256")!=ph or citizen["features_sha256"]!=fh
            or citizen["model_summary_sha256"]!=mh or citizen["predictions_sha256"]!=ph
            or fs["resolution_provenance_sha256"]!=rh or citizen["resolution_provenance_sha256"]!=rh
            or fs["resolution_summary_sha256"]!=sh or citizen["audit_summary_sha256"]!=ah
            or fs["resolution_audit_sha256"]!=resolution["audit_sha256"]
            or file_digest(args.audit_dir/"source-audit.local.json")!=resolution["audit_sha256"]
            or models["all_raw"]["status"]!="exploratory_nested_cv_completed"
            or citizen["status"]!="exploratory_common_cohort_completed"
            or citizen["comparison_quantity"]!="SOC"):
        raise ValueError("Input evidence mismatch; use the exact matching run directories")
    paths=resolve_lab_paths(args.lab)
    expected={r["file"]:r["sha256"] for r in audit["lab_sources"]}
    actual={x.name:file_digest(x) for x in paths}
    if len(actual)!=len(paths) or expected!=actual or citizen["lab_sources"]!=actual:
        raise ValueError("Workbook bytes differ from citizen/audit evidence")
    lab=read_lab_workbooks(paths)
    if any(file_digest(x)!=actual[x.name] for x in paths):
        raise RuntimeError("Workbook changed during read")
    quantity=citizen["citizen_input_quantity"]
    factors=citizen["sensitivity_factors"]
    if not factors or factors[0]!=citizen["primary_som_to_soc_divisor"]:
        raise ValueError("Invalid prior sensitivity scenarios")
    rebuilt,common=compare_common(records,preds["all_raw"],citizen_values(prov,lab),
                                  citizen_quantity=quantity,som_factor=factors[0],
                                  sensitivity_factors=factors[1:])
    # Require identical sample-level rows from the earlier successful benchmark,
    # even though its legacy private file has no recorded digest.
    previous,private_hash=read_json(args.citizen_dir/"citizen-comparison.local.json")
    if common!=previous:
        raise ValueError("Reconstructed citizen rows differ from prior benchmark")
    for key in ("common_n","citizen_dispositions","common_sources","sensitivity_factors"):
        if rebuilt[key]!=citizen[key]:
            raise ValueError("Reconstructed citizen summary differs: "+key)
    print(f"Matched {len(common)} samples; fitting all models on shared folds",flush=True)
    summary,private=evaluate_hybrid(records,common,quantity=quantity,factors=factors)
    summary.update({"code_revision":revision,"features_sha256":fh,"model_summary_sha256":mh,
                    "prior_predictions_sha256":ph,"citizen_summary_sha256":ch,
                    "citizen_private_sha256":private_hash,"resolution_provenance_sha256":rh,
                    "audit_summary_sha256":ah,"lab_sources":actual,
                    "versions":{n:importlib.metadata.version(n) for n in ("numpy","pandas","scikit-learn")}})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    payload=(json.dumps(private,indent=2,allow_nan=False)+"\n").encode()
    (args.out/"hybrid-predictions.local.json").write_bytes(payload)
    summary["predictions_sha256"]=hashlib.sha256(payload).hexdigest()
    (args.out/"hybrid-comparison-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for scenario in summary["sensitivity"]:
        print("SOM/SOC divisor",scenario["som_to_soc_divisor"])
        for name,m in scenario["models"].items():
            print(f"{name:32} MAE={m['mae_pct_points']:.4f} RMSE={m['rmse_pct_points']:.4f}")
    print("Aggregate evidence:",args.out/"hybrid-comparison-summary.json")


if __name__=="__main__":
    main()
