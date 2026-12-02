#!/usr/bin/env python3
"""Generate the Phase 4C scientific HTML report from aggregate JSON only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.scientific_report import FILES,read_summary,validate,render


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in FILES:
        parser.add_argument("--"+key+"-dir",type=Path,required=True)
    parser.add_argument("--historical-model-summary",type=Path,action="append",default=[],
                        help="Optional earlier model comparison summary; repeat in chronological order")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    os.umask(0o077)
    if args.out.exists():
        parser.error("Choose a fresh output directory")
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip():
        parser.error("Use a clean tracked checkout")
    data={}; hashes={}
    for key,filename in FILES.items():
        data[key],hashes[key]=read_summary(getattr(args,key+"_dir")/filename)
    checks=validate(data,hashes)
    history=[]
    for i,path in enumerate(args.historical_model_summary,1):
        obj,digest=read_summary(path)
        if obj["all_raw"]["status"]!="exploratory_nested_cv_completed":
            raise ValueError("Historical model comparison did not complete")
        history.append((f"Historical run {i}",obj,digest))
    report=render(data,hashes,checks,revision=revision,historical=history)
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    payload=report.encode("utf-8")
    (args.out/"index.html").write_bytes(payload)
    manifest={"status":"aggregate_report_generated","generator_revision":revision,
              "aggregate_checks_passed":checks,"inputs":{k:{"filename":FILES[k],"sha256":v} for k,v in hashes.items()},
              "historical_inputs":[{"label":label,"sha256":digest} for label,_,digest in history],
              "report_sha256":hashlib.sha256(payload).hexdigest(),
              "private_artifacts_verified":False,"independent_validation":False}
    (args.out/"report-manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print("Aggregate evidence checks passed:",len(checks))
    print("Report:",args.out/"index.html")
    print("Manifest:",args.out/"report-manifest.json")


if __name__=="__main__":
    main()
