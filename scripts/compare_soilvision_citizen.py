#!/usr/bin/env python3
"""Compare citizen estimates, the legacy formula and existing raw OOF models."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from soil_color_orgc.citizen_benchmark import citizen_values,compare_common
from soil_color_orgc.lab_io import resolve_lab_paths,read_lab_workbooks
from soil_color_orgc.validation import file_digest


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--features-dir",type=Path,required=True)
    p.add_argument("--models-dir",type=Path,required=True)
    p.add_argument("--resolution-dir",type=Path,required=True)
    p.add_argument("--audit-dir",type=Path,required=True)
    p.add_argument("--lab",nargs="+",required=True)
    p.add_argument("--citizen-quantity",choices=["SOC","SOM"],required=True,help="Quantity stored in orgC_CS, not original app label")
    p.add_argument("--som-factor",type=float,default=1.724)
    p.add_argument("--sensitivity-factors",type=float,nargs="*",default=[2.0])
    p.add_argument("--ack-citizen-and-lab-mass-percent",choices=["yes"],required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    os.umask(0o077)
    if args.out.exists():
        p.error("Choose a fresh output directory")
    records,features_hash=read_json(args.features_dir/"paired-features.local.json")
    fs,_=read_json(args.features_dir/"expanded-feature-summary.json")
    model,model_hash=read_json(args.models_dir/"model-comparison-summary.json")
    predictions,pred_hash=read_json(args.models_dir/"model-predictions.local.json")
    prov,prov_hash=read_json(args.resolution_dir/"resolution-provenance.local.json")
    resolution,res_hash=read_json(args.resolution_dir/"resolution-summary.json")
    audit,audit_summary_hash=read_json(args.audit_dir/"audit-summary.json")
    if (model["features_sha256"]!=features_hash or model.get("predictions_sha256")!=pred_hash
            or fs.get("features_sha256",features_hash)!=features_hash
            or fs["resolution_provenance_sha256"]!=prov_hash or fs["resolution_summary_sha256"]!=res_hash
            or fs["resolution_audit_sha256"]!=resolution["audit_sha256"]
            or file_digest(args.audit_dir/"source-audit.local.json")!=resolution["audit_sha256"]
            or model["all_raw"]["status"]!="exploratory_nested_cv_completed"):
        raise ValueError("Feature, model or provenance evidence mismatch; rerun comparison with current script")
    paths=resolve_lab_paths(args.lab)
    expected={r["file"]:r["sha256"] for r in audit["lab_sources"]}
    actual={x.name:file_digest(x) for x in paths}
    if len(actual)!=len(paths) or expected!=actual:
        raise ValueError("Laboratory inputs differ from audited workbook bytes")
    lab=read_lab_workbooks(paths)
    if any(file_digest(x)!=actual[x.name] for x in paths):
        raise RuntimeError("Workbook changed during read")
    citizens=citizen_values(prov,lab)
    summary,common=compare_common(records,predictions["all_raw"],citizens,
                                  citizen_quantity=args.citizen_quantity,som_factor=args.som_factor,
                                  sensitivity_factors=args.sensitivity_factors)
    summary.update({"features_sha256":features_hash,"model_summary_sha256":model_hash,
                    "predictions_sha256":pred_hash,"resolution_provenance_sha256":prov_hash,
                    "audit_summary_sha256":audit_summary_hash,"lab_sources":actual,
                    "limitations":["Operator confirms laboratory SOC and stored citizen quantity in comparable dry-soil mass percent.",
                                   "SOM conversion is approximate and convention-based; sensitivity factors are fixed before analysis, not tuned.",
                                   "Citizen estimates are observed, not fitted. Disagreements and invalid values excluded.",
                                   "Heuristic applied to current raw Lab and Munsell (not historical image pipeline).",
                                   "Models use existing nested out-of-fold predictions; common subset not used for retuning.",
                                   "Sample-level CV is exploratory, not independent site/camera validation. No combined model or deployment."]})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    for name,obj in (("citizen-comparison-summary.json",summary),("citizen-comparison.local.json",common)):
        (args.out/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
