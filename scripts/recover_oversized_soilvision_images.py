#!/usr/bin/env python3
"""Offline recovery, fidelity gate and complete feature extraction."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.analysis import Reference
from soil_color_orgc.expanded_validation import read_reviewed_manifest, summarize
from soil_color_orgc.offline_recovery import recover


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--resolution-dir",type=Path,required=True)
    p.add_argument("--reference",type=Path,default=Path("data/munsell/rit_munsell.csv"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--ack-trusted-local-images-and-reviewed-manifest",choices=["yes"],required=True)
    args=p.parse_args()
    os.umask(0o077)
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip():
        p.error("Use a clean tracked checkout")
    rows,provenance=read_reviewed_manifest(args.manifest,args.resolution_dir)
    ref=Reference.from_csv(args.reference)
    records,recovery,private=recover(rows,ref,args.out)
    def write(name,obj):
        payload=(json.dumps(obj,indent=2,allow_nan=False)+"\n").encode()
        with (args.out/name).open("xb") as f:
            f.write(payload)
        return hashlib.sha256(payload).hexdigest()
    write("preprocessing-provenance.local.json",private)
    summary={**provenance,"code_revision":revision,"reference_sha256":ref.sha256,
             "method_version":"soil-colour-v2-preview",
             "versions":{n:importlib.metadata.version(n) for n in
                         ("numpy","pandas","scikit-learn","colour-science","opencv-python-headless","Pillow")},
             "recovery":recovery}
    if records is not None:
        summary.update(summarize(records))
        summary["features_sha256"]=write("paired-features.local.json",records)
        summary["limitations"].append("Recovered inputs are offline lossless sRGB derivatives; fidelity gate on existing legacy controls is not independent camera validation.")
    else:
        summary["status"]="control_gate_failed"
    write("expanded-feature-summary.json",summary)
    print(json.dumps(summary,indent=2,allow_nan=False))
    if records is None:
        raise SystemExit("Fidelity gate failed; no model-ready cache produced")


if __name__=="__main__":
    main()
