#!/usr/bin/env python3
"""Offline current-service extraction for explicitly reviewed expanded dataset."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.analysis import Reference
from soil_color_orgc.validation import extract_pairs
from soil_color_orgc.expanded_validation import read_reviewed_manifest, summarize


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--resolution-dir",type=Path,required=True)
    p.add_argument("--reference",type=Path,default=Path("data/munsell/rit_munsell.csv"))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--ack-identity-lab-percent-and-groups",choices=["yes"],required=True)
    args=p.parse_args()
    os.umask(0o077)
    if args.out.exists():
        p.error("Choose a fresh output directory")
    rows,provenance=read_reviewed_manifest(args.manifest,args.resolution_dir)
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()
    dirty=bool(subprocess.check_output(["git","status","--porcelain","--untracked-files=no"],cwd=root,text=True).strip())
    if dirty:
        p.error("Use a clean tracked checkout for reproducible extraction")
    reference=Reference.from_csv(args.reference)
    print(f"Extracting {len(rows)} reviewed photographs using current service method",flush=True)
    records=extract_pairs(rows,reference)
    summary=summarize(records)
    summary.update(provenance)
    summary.update({"code_revision":revision,"reference_sha256":reference.sha256,
                    "method_version":"soil-colour-v2-preview",
                    "versions":{n:importlib.metadata.version(n) for n in
                                ("numpy","pandas","scikit-learn","colour-science","opencv-python-headless","Pillow")}})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    for name,obj in (("expanded-feature-summary.json",summary),("paired-features.local.json",records)):
        with (args.out/name).open("w",encoding="utf-8") as f:
            json.dump(obj,f,indent=2,allow_nan=False)
            f.write("\n")
    print(json.dumps(summary,indent=2,allow_nan=False))
    print("Aggregate evidence:",args.out/"expanded-feature-summary.json")


if __name__=="__main__":
    main()
