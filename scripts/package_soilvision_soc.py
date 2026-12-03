#!/usr/bin/env python3
"""Package approved experimental model candidates; no deployment or public release."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.package_soc import package,canonical
from soil_color_orgc.scientific_report import read_summary
from soil_color_orgc.frozen_soc import load_model, predict


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("features","models","descriptors","uncertainty","extended","report"):
        parser.add_argument("--"+key+"-dir",type=Path,required=True)
    parser.add_argument("--ack-experimental-private-artifacts",choices=["yes"],required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    os.umask(0o077)
    if args.out.exists():
        parser.error("Choose a fresh output directory")
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip():
        parser.error("Use a clean tracked checkout")
    manifest,mhash=read_summary(args.report_dir/"report-manifest.json")
    html_hash=hashlib.sha256((args.report_dir/"index.html").read_bytes()).hexdigest()
    if (manifest["status"]!="aggregate_report_generated" or manifest["report_sha256"]!=html_hash
            or manifest["independent_validation"] is not False or len(manifest["aggregate_checks_passed"])<70):
        raise ValueError("Invalid report evidence")
    summaries={}; hashes={}
    for key,filename in (("features","expanded-feature-summary.json"),("models","model-comparison-summary.json"),
                         ("descriptors","descriptor-audit-summary.json"),("uncertainty","uncertainty-summary.json"),
                         ("extended","descriptor-uncertainty-summary.json")):
        summaries[key],hashes[key]=read_summary(getattr(args,key+"_dir")/filename)
        if manifest["inputs"][key]["sha256"]!=hashes[key]:
            raise ValueError("Summary differs from reviewed report: "+key)
    def private(path,expected):
        payload=path.read_bytes()
        if hashlib.sha256(payload).hexdigest()!=expected:
            raise ValueError("Private evidence digest mismatch: "+path.name)
        return json.loads(payload)
    f,m,d,u,e=(summaries[k] for k in ("features","models","descriptors","uncertainty","extended"))
    records=private(args.features_dir/"paired-features.local.json",f["features_sha256"])
    prior=private(args.models_dir/"model-predictions.local.json",m["predictions_sha256"])
    matches=private(args.descriptors_dir/"descriptor-matches.local.json",d["matches_sha256"])
    if (f["status"]!="feature_extraction_completed" or not f["recovery"]["control_gate_passed"]
            or m["all_raw"]["status"]!="exploratory_nested_cv_completed"
            or d["status"]!="descriptor_audit_completed"
            or u["status"]!="exploratory_split_conformal_cv_completed"
            or e["status"]!="exploratory_descriptor_split_conformal_cv_completed"
            or any(v["features_sha256"]!=f["features_sha256"] for v in (m,d,u,e))
            or any(v["feature_summary_sha256"]!=hashes["features"] for v in (d,u,e))
            or any(v["model_summary_sha256"]!=hashes["models"] or v["prior_predictions_sha256"]!=m["predictions_sha256"] for v in (u,e))
            or e["descriptor_audit_sha256"]!=hashes["descriptors"] or e["descriptor_matches_sha256"]!=d["matches_sha256"]
            or u["citizen_data_used"] is not False or d["citizen_som_used"] is not False
            or e["citizen_som_used"] is not False or e["structure_used"] is not False
            or not (f["cohorts"]["all_raw"]["n"]==m["all_raw"]["n"]==d["n"]==u["n"]==e["source_raw_n"]==len(matches)==len(prior["all_raw"]))
            or e["n"]!=d["cohorts"]["both_available"]["n"]):
        raise ValueError("Inconsistent packaging evidence")
    provenance={"code_revision":revision,"report_manifest_sha256":mhash,"report_sha256":html_hash,
                "summary_sha256":hashes,"features_sha256":f["features_sha256"],
                "prior_predictions_sha256":m["predictions_sha256"],"descriptor_matches_sha256":d["matches_sha256"],
                "reference_sha256":f["reference_sha256"],"method_version":f["method_version"],
                "versions":{k:importlib.metadata.version(k) for k in ("numpy","pandas","scikit-learn")}}
    if f["method_version"]!="soil-colour-v2-preview":
        raise ValueError("Unsupported feature extraction version")
    print("Fitting and calibrating experimental SOC artifacts",flush=True)
    models,summary,partitions=package(records,matches,prior["all_raw"],
                                      reference_sha256=f["reference_sha256"],provenance=provenance)
    if summary["models"]["basic"]["n"]!=u["n"] or summary["models"]["enhanced"]["n"]!=e["n"]:
        raise ValueError("Packaged cohort mismatch")
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    digests={}
    for mode,model in models.items():
        name=mode+"-soc-model.local.json"
        payload=canonical(model)
        (args.out/name).write_bytes(payload)
        digests[mode]={"filename":name,"sha256":hashlib.sha256(payload).hexdigest()}
    # Verify bytes and loader, and exercise both routes using synthetic Lab only.
    loaded={k:load_model(args.out/v["filename"],v["sha256"]) for k,v in digests.items()}
    synthetic=[40.,12.,24.]
    basic=predict(loaded["basic"],loaded["enhanced"],synthetic)
    supported=[c for c,n in loaded["enhanced"]["domain"]["texture_group_counts"].items() if n>=10]
    enhanced=predict(loaded["basic"],loaded["enhanced"],synthetic,supported[0]) if supported else None
    if basic["mode"]!="basic" or enhanced is None or enhanced["mode"]!="enhanced":
        raise RuntimeError("Portable routing smoke test failed")
    private_payload=canonical(partitions)
    (args.out/"model-partitions.local.json").write_bytes(private_payload)
    summary.update(artifacts=digests,partitions_sha256=hashlib.sha256(private_payload).hexdigest(),
                   loader_smoke_passed=True)
    (args.out/"model-package-summary.json").write_bytes(canonical(summary))
    print("Release:",summary["release_id"])
    for mode,v in summary["models"].items():
        print(mode,"training",v["training_n"],"calibration",v["calibration_n"],"parity",v["portable_parity_max_abs_delta_pp"])
    print("Aggregate evidence:",args.out/"model-package-summary.json")


if __name__=="__main__":
    main()
