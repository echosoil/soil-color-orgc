#!/usr/bin/env python3
"""Audit canonical CSV soil structure and texture against verified recovered features."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from soil_color_orgc.soil_descriptor_audit import audit_descriptors,read_descriptors
from soil_color_orgc.validation import file_digest


def read_json(path):
    payload=Path(path).read_bytes()
    return json.loads(payload),hashlib.sha256(payload).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples",required=True,type=Path)
    parser.add_argument("--features-dir",required=True,type=Path)
    parser.add_argument("--resolution-dir",required=True,type=Path)
    parser.add_argument("--ack-unique-full-for-bare",choices=["yes"],
                        help="After reviewing candidate IDs, confirm unique full QR represents bare lab identity")
    parser.add_argument("--out",required=True,type=Path)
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
    prov,ph=read_json(args.resolution_dir/"resolution-provenance.local.json")
    resolution,rh=read_json(args.resolution_dir/"resolution-summary.json")
    if (fs.get("features_sha256")!=fh or fs["resolution_provenance_sha256"]!=ph
            or fs["resolution_summary_sha256"]!=rh
            or fs["resolution_audit_sha256"]!=resolution["audit_sha256"]
            or fs["status"]!="feature_extraction_completed"
            or len(prov)!=resolution["resolved_unreviewed_candidates"]):
        raise ValueError("Feature and resolution evidence mismatch")
    before=file_digest(args.samples)
    source,counts=read_descriptors(args.samples)
    if file_digest(args.samples)!=before:
        raise RuntimeError("Canonical CSV changed during audit")
    summary,rows=audit_descriptors(records,prov,source,
                                  approve_unique_full_for_bare=args.ack_unique_full_for_bare=="yes")
    if summary["n"]!=fs["cohorts"]["all_raw"]["n"]:
        raise ValueError("Raw cohort count mismatch")
    summary.update({"code_revision":revision,"samples_csv_sha256":before,
                    "features_sha256":fh,"feature_summary_sha256":fsh,
                    "resolution_provenance_sha256":ph,"resolution_summary_sha256":rh,
                    "csv_counts":counts})
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    payload=(json.dumps(rows,indent=2,allow_nan=False)+"\n").encode()
    (args.out/"descriptor-matches.local.json").write_bytes(payload)
    summary["matches_sha256"]=hashlib.sha256(payload).hexdigest()
    (args.out/"descriptor-audit-summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2,allow_nan=False))
    print("Private matching evidence:",args.out/"descriptor-matches.local.json")


if __name__=="__main__":
    main()
