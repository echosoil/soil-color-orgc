#!/usr/bin/env python3
"""Resolve audited candidate matches by explicit policies, never silently select disputed targets."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
import os
from pathlib import Path

TOL=1e-6
TARGET_FLAGS={"conflicting_lab_targets","historical_recent_target_changed","source_export_target_mismatch"}


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def identifier(row):
    return str(row["id"]).strip().upper()


def selector(row):
    return (row["source_file"],row["source_sheet"],str(row["row_ordinal_after_blank_row_removal"]))


def load_decisions(path):
    if path is None:
        return {}
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.DictReader(f))
    decisions={}
    for row in rows:
        if not any(row.get(k,"").strip() for k in ("source_file","source_sheet","row_ordinal","reason")):
            continue
        code=row["code"].strip().upper()
        fields=tuple(row[k].strip() for k in ("source_file","source_sheet","row_ordinal"))
        reason=row["reason"].strip()
        if not code or code in decisions or not all(fields) or not reason:
            raise ValueError("Each target decision requires unique code, exact source selector and reason")
        decisions[code]=(fields,reason)
    return decisions


def resolve(samples, alias=False, prefer_gray=False, decisions=None):
    decisions=decisions or {}
    used=set()
    manifest=[]
    provenance=[]
    exclusions=[]
    for item in samples:
        code=item["code"]
        sources=item["lab_records"]
        photos=item["photo_candidates"]
        remaining=set(item["flags"])
        resolved=[]
        ids={identifier(r) for r in sources}
        suffixed=ids-{code}
        canonical=next(iter(suffixed)) if len(suffixed)==1 else code
        if "multiple_full_lab_ids" in remaining and alias and code in ids and len(suffixed)==1:
            remaining.remove("multiple_full_lab_ids")
            resolved.append("approved_bare_to_single_full_id")
        chosen=None
        target_reason=None
        if code in decisions:
            if not remaining & TARGET_FLAGS:
                raise ValueError("Target decision supplied for code without disputed target: "+code)
            wanted,reason=decisions[code]
            matches=[r for r in sources if selector(r)==wanted and r["orgC_lab"] is not None]
            if len(matches)!=1:
                raise ValueError("Target decision does not identify exactly one valid source row: "+code)
            chosen=matches[0]
            target_reason=reason
            used.add(code)
            resolved.extend(sorted(remaining & TARGET_FLAGS))
            remaining-=TARGET_FLAGS
        elif not remaining & TARGET_FLAGS:
            valid=[r for r in sources if r["orgC_lab"] is not None]
            if valid:
                vals=[float(r["orgC_lab"]) for r in valid]
                if any(not math.isfinite(v) or not 0<=v<=100 for v in vals):
                    remaining.add("invalid_lab_target")
                elif max(vals)-min(vals)>TOL:
                    remaining.add("conflicting_lab_targets")
                else:
                    # Equal targets only; deterministic representative, not newest-file precedence.
                    chosen=sorted(valid,key=selector)[0]
                    target_reason="agreeing source values within tolerance"
        selected_photo=photos[0] if len(photos)==1 else None
        if "multiple_photo_candidates" in remaining and prefer_gray and len(photos)==2:
            gray=[p for p in photos if p["source"]=="with_gray"]
            legacy=[p for p in photos if p["source"]=="without_gray"]
            if len(gray)==len(legacy)==1:
                selected_photo=gray[0]
                remaining.remove("multiple_photo_candidates")
                resolved.append("predefined_gray_photo_preference")
        if not chosen:
            remaining.add("target_unresolved")
        if not selected_photo:
            remaining.add("photo_unresolved")
        if not ids or len(suffixed)>1:
            remaining.add("identity_unresolved")
        if remaining:
            exclusions.append({"code":code,"remaining_flags":sorted(remaining),"resolved_flags":resolved,
                               "lab_records":sources,"photo_candidates":photos})
            continue
        manifest.append({"sample_id":canonical,"group_id":"","image_path":selected_photo["path"],
                         "orgC_lab":chosen["orgC_lab"],"soil_roi":"","gray_roi":"",
                         "image_source":selected_photo["source"],"reviewed":"",
                         "historical_test":item["historical_test"]})
        provenance.append({"code":code,"sample_id":canonical,"resolved_flags":resolved,
                           "all_lab_records":sources,"selected_lab_record":chosen,
                           "target_selection_reason":target_reason,
                           "all_photo_candidates":photos,"selected_photo":selected_photo,
                           "historical_test":item["historical_test"]})
    if set(decisions)!=used:
        raise ValueError("Decision references absent or unprocessed sample code")
    if len({r["sample_id"] for r in manifest})!=len(manifest):
        raise ValueError("Duplicate canonical sample ID")
    return manifest,provenance,exclusions


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit-dir",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--ack-prefix-aliases",choices=["yes"],help="Confirm bare code and unique suffixed ID represent same physical sample")
    p.add_argument("--prefer-gray",action="store_true",help="Predefined primary image rule; only one photo per source")
    p.add_argument("--target-decisions",type=Path,help="Optional reviewed source-row selections with reasons")
    args=p.parse_args()
    os.umask(0o077)
    source=args.audit_dir/"source-audit.local.json"
    before=sha(source)
    data=json.loads(source.read_text(encoding="utf-8"))
    if sha(source)!=before:
        raise RuntimeError("Audit changed during read")
    decisions=load_decisions(args.target_decisions)
    rows,provenance,excluded=resolve(data["samples"],alias=args.ack_prefix_aliases=="yes",
                                      prefer_gray=args.prefer_gray,decisions=decisions)
    args.out.mkdir(parents=True,exist_ok=False,mode=0o700)
    def write_csv(name,fields,records):
        with (args.out/name).open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=fields)
            w.writeheader()
            w.writerows(records)
    write_csv("manifest_resolved_unreviewed.local.csv",["sample_id","group_id","image_path","orgC_lab","soil_roi","gray_roi","image_source","reviewed","historical_test"],rows)
    disputed=[r for r in data["samples"] if set(r["flags"]) & TARGET_FLAGS and r["code"] not in decisions]
    write_csv("target-decisions-template.local.csv",["code","source_file","source_sheet","row_ordinal","reason"],
              [{"code":r["code"]} for r in disputed])
    write_csv("target-source-options.local.csv",["code","source_file","source_sheet","row_ordinal","id","orgC_lab"],
              [{"code":r["code"],"source_file":s["source_file"],"source_sheet":s["source_sheet"],
                "row_ordinal":s["row_ordinal_after_blank_row_removal"],"id":s["id"],"orgC_lab":s["orgC_lab"]}
               for r in disputed for s in r["lab_records"]])
    summary={"audit_sha256":before,"decision_sha256":sha(args.target_decisions) if args.target_decisions else None,
             "policies":{"prefix_aliases_acknowledged":args.ack_prefix_aliases=="yes","prefer_gray":args.prefer_gray},
             "audit_codes":len(data["samples"]),"resolved_unreviewed_candidates":len(rows),
             "excluded_codes":len(excluded),"unresolved_disputed_targets":len(disputed),
             "explicit_target_decisions":len(decisions),
             "image_sources":dict(Counter(r["image_source"] for r in rows)),
             "resolved_flags_nonexclusive":dict(Counter(f for r in provenance for f in r["resolved_flags"])),
             "remaining_flags_nonexclusive":dict(Counter(f for r in excluded for f in r["remaining_flags"])),
             "historical_test_candidates":sum(r["historical_test"] for r in rows),
             "high_carbon_counts":{str(t):sum(r["orgC_lab"]>t for r in rows) for t in (4,8,15,25)},
             "limitations":["Candidate manifest is not approved training data; group IDs and reviewed fields remain blank.",
                            "No source workbooks changed, no image extraction or training.",
                            "Prefix alias acknowledgement is an operator assumption; verify sample identity and units.",
                            "Historical test membership is not independent validation."]}
    for name,obj in (("resolution-summary.json",summary),("resolution-provenance.local.json",provenance),
                     ("excluded.local.json",excluded)):
        (args.out/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2,allow_nan=False))
    print("Review candidates and assign scientific groups before feature extraction:",args.out)


if __name__=="__main__":
    main()
