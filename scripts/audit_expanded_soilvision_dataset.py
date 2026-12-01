#!/usr/bin/env python3
"""Private Phase 4C inventory; propose matches, never resolve conflicting lab targets."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re

import pandas as pd

from soil_color_orgc.lab_io import read_lab_workbooks, resolve_lab_paths

SUPPORTED = {".jpg", ".jpeg", ".jfif", ".png", ".webp"}
TOL = 1e-6


def code(value):
    m = re.fullmatch(r"([A-Za-z]{4})(?:-\d+)?", str(value).strip())
    return m.group(1).upper() if m else None


def target(value):
    try:
        x = float(value)
        return x if math.isfinite(x) and 0 <= x <= 100 else None
    except (TypeError, ValueError):
        return None


def historical(path, id_column, value_column):
    df = pd.read_csv(path)
    if not {id_column, value_column}.issubset(df.columns):
        raise ValueError("Historical export missing required columns")
    result = {}
    for _, row in df.iterrows():
        key = code(row[id_column])
        y = target(row[value_column])
        if not key or key in result or y is None:
            raise ValueError("Historical export contains invalid or duplicate sample codes/targets")
        result[key] = y
    return result


def lab_inventory(lab):
    rows = defaultdict(list)
    unmatched = []
    for _, row in lab.iterrows():
        ident = str(row["ID"]).strip()
        key = code(ident)
        v = row["orgC_lab"]
        item = {"id": ident, "orgC_lab": target(v),
                "target_missing": bool(pd.isna(v) or str(v).strip() == ""),
                "source_file": str(row["_lab_source_file"]),
                "source_sheet": str(row["_lab_source_sheet"]),
                "source_order": int(row["_lab_source_order"]),
                "row_ordinal_after_blank_row_removal": int(row["_lab_row_order"])+1}
        if key:
            rows[key].append(item)
        else:
            unmatched.append(item)
    return rows, unmatched


def photo_inventory(gray, legacy):
    rows = defaultdict(list)
    unmatched = []
    for source, folder in (("with_gray",gray),("without_gray",legacy)):
        for path in sorted(folder.iterdir()):
            if not path.is_file():
                continue
            key = code(path.stem)
            if path.suffix.lower() not in SUPPORTED:
                if path.suffix.lower() in {".tif",".tiff",".bmp",".heic",".heif"}:
                    unmatched.append({"path":str(path.resolve()),"source":source,
                                      "reason":"unsupported_service_format"})
                continue
            item = {"path":str(path.resolve()),"source":source}
            if key:
                rows[key].append(item)
            else:
                unmatched.append({**item,"reason":"unparsed_filename"})
    return rows, unmatched


def build_audit(labs, photos, old, recent, test):
    proposals, audit = [], []
    for key in sorted(set(labs)|set(photos)|set(old)|set(recent)):
        sources = labs.get(key, [])
        images = photos.get(key, [])
        flags = []
        ids = {r["id"].strip().upper() for r in sources}
        values = [r["orgC_lab"] for r in sources if r["orgC_lab"] is not None]
        if not sources:
            flags.append("no_lab_record")
        if len(ids)>1:
            flags.append("multiple_full_lab_ids")
        if not values:
            flags.append("no_valid_target")
        if any(r["orgC_lab"] is None and not r["target_missing"] for r in sources):
            flags.append("invalid_lab_target")
        if values and max(values)-min(values)>TOL:
            flags.append("conflicting_lab_targets")
        if key in old and key in recent and abs(old[key]-recent[key])>TOL:
            flags.append("historical_recent_target_changed")
        if values and any(abs(values[0]-v)>TOL for v in (old.get(key),recent.get(key)) if v is not None):
            flags.append("source_export_target_mismatch")
        if not images:
            flags.append("no_supported_photo")
        elif len(images)>1:
            flags.append("multiple_photo_candidates")
        item={"code":key,"flags":flags,"lab_records":sources,"photo_candidates":images,
              "historical_orgC":old.get(key),"recent_orgC":recent.get(key),
              "historical_test":key in test}
        audit.append(item)
        # Only propose unambiguous rows; no preference for later workbooks or grey photos.
        if not flags:
            proposals.append({"sample_id":sources[0]["id"],"group_id":"",
                              "image_path":images[0]["path"],"orgC_lab":values[0],
                              "soil_roi":"","gray_roi":"","image_source":images[0]["source"],
                              "reviewed":"","historical_test":key in test})
    return proposals,audit


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lab",nargs="+",required=True)
    p.add_argument("--gray",type=Path,required=True)
    p.add_argument("--legacy",type=Path,required=True)
    p.add_argument("--historical-features",type=Path,required=True)
    p.add_argument("--historical-split",type=Path,required=True)
    p.add_argument("--recent-manifest",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    os.umask(0o077)
    if args.out.exists():
        p.error("Choose a fresh output directory")
    if args.gray.resolve()==args.legacy.resolve():
        p.error("Use distinct image directories")
    paths=resolve_lab_paths(args.lab)
    lab=read_lab_workbooks(paths)
    labs,unparsed_lab=lab_inventory(lab)
    photos,unparsed_photos=photo_inventory(args.gray,args.legacy)
    old=historical(args.historical_features,"SampleCode","orgC_lab")
    recent=historical(args.recent_manifest,"sample_id","orgC_lab")
    split=pd.read_csv(args.historical_split)
    keys=split["SampleCode"].map(code)
    labels=split["split"].astype(str).str.strip().str.lower()
    if keys.isna().any() or keys.duplicated().any() or set(keys)!=set(old) or not set(labels)<={"train","test"}:
        raise ValueError("Historical split does not match historical features")
    test=set(keys[labels=="test"])
    proposals,audit=build_audit(labs,photos,old,recent,test)
    flags=Counter(f for r in audit for f in r["flags"])
    summary={"historical_unique":len(old),"recent_unique":len(recent),
             "historical_only":len(set(old)-set(recent)),
             "recent_only":len(set(recent)-set(old)),
             "common":len(set(old)&set(recent)),
             "historical_test_n":len(test),"historical_test_in_recent":len(test&set(recent)),
             "lab_source_rows":len(lab),"lab_unique_parsed_codes":len(labs),
             "photo_unique_parsed_codes":len(photos),"unparsed_lab_rows":len(unparsed_lab),
             "unsupported_or_unparsed_photos":len(unparsed_photos),
             "proposed_unreviewed_matches":len(proposals),
             "proposal_image_sources":dict(Counter(r["image_source"] for r in proposals)),
             "codes_with_flags":sum(bool(r["flags"]) for r in audit),
             "flag_counts_nonexclusive":dict(flags),
             "proposed_high_carbon_counts":{str(t):sum(r["orgC_lab"]>t for r in proposals) for t in (4,8,15,25)},
             "lab_sources":[{"file":path.name,"sha256":digest(path)} for path in paths],
             "historical_features_sha256":digest(args.historical_features),
             "historical_split_sha256":digest(args.historical_split),
             "recent_manifest_sha256":digest(args.recent_manifest),
             "limitations":["Proposed prefix matches require physical identity and unit review.",
                            "All conflicting targets, export disagreements and multiple photo candidates require manual resolution.",
                            "Historical test set is not independent of recent exploratory work.",
                            "No training or image analysis performed. No source files modified."]}
    args.out.mkdir(parents=True,mode=0o700,exist_ok=False)
    with (args.out/"manifest_proposed.local.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=["sample_id","group_id","image_path","orgC_lab","soil_roi","gray_roi","image_source","reviewed","historical_test"])
        writer.writeheader()
        writer.writerows(proposals)
    for name,obj in (("audit-summary.json",summary),("source-audit.local.json",
                    {"samples":audit,"unparsed_lab":unparsed_lab,"unparsed_photos":unparsed_photos})):
        (args.out/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2,allow_nan=False))
    print("Private review outputs:",args.out)


if __name__=="__main__":
    main()
