"""Reviewed expanded manifest and feature-only cohort diagnostics."""
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np

from .validation import read_manifest, file_digest
from .model_comparison import usable_raw


def boolean(value):
    if isinstance(value, bool):
        return value
    if str(value).strip().lower() in {"true","false"}:
        return str(value).strip().lower()=="true"
    raise ValueError("Historical membership must be true or false")


def read_reviewed_manifest(path, resolution_dir):
    path=Path(path)
    resolution_dir=Path(resolution_dir)
    provenance_path=resolution_dir/"resolution-provenance.local.json"
    summary_path=resolution_dir/"resolution-summary.json"
    sources=[path,provenance_path,summary_path]
    hashes={p.name:file_digest(p) for p in sources}
    provenance=json.loads(provenance_path.read_text(encoding="utf-8"))
    resolution=json.loads(summary_path.read_text(encoding="utf-8"))
    by_id={r["sample_id"]:r for r in provenance}
    if len(by_id)!=len(provenance) or len(by_id)!=resolution["resolved_unreviewed_candidates"]:
        raise ValueError("Resolution provenance and summary disagree")
    rows=read_manifest(path)
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not {"reviewed","image_source","historical_test"}.issubset(reader.fieldnames or []):
            raise ValueError("Expanded manifest requires reviewed, image_source, historical_test")
        metadata=list(reader)
    if len(metadata)!=len(rows):
        raise ValueError("Manifest rows disagree")
    for row,meta in zip(rows,metadata):
        if meta["reviewed"].strip().lower()!="yes":
            raise ValueError("Every included row must be explicitly reviewed=yes: "+row["sample_id"])
        source=meta["image_source"].strip()
        if source not in {"with_gray","without_gray"}:
            raise ValueError("Invalid image source")
        historic=boolean(meta["historical_test"])
        original=by_id.get(row["sample_id"])
        if original is None:
            raise ValueError("Sample absent from resolution provenance")
        photo=original["selected_photo"]
        if (row["orgC_lab"]!=float(original["selected_lab_record"]["orgC_lab"])
                or row["image_path"].resolve()!=Path(photo["path"]).resolve()
                or source!=photo["source"] or historic!=boolean(original["historical_test"])):
            raise ValueError("Reviewed row differs from resolved source: "+row["sample_id"])
        if source=="without_gray" and row["gray_roi"] is not None:
            raise ValueError("Legacy image cannot have gray ROI")
        row.update(image_source=source,historical_test=historic)
    if any(file_digest(p)!=hashes[p.name] for p in sources):
        raise RuntimeError("Review inputs changed during read")
    return rows,{"manifest_sha256":hashes[path.name],
                 "resolution_provenance_sha256":hashes[provenance_path.name],
                 "resolution_summary_sha256":hashes[summary_path.name],
                 "resolution_audit_sha256":resolution["audit_sha256"],
                 "resolution_candidate_count":len(by_id),
                 "reviewed_subset_count":len(rows)}


def target_distribution(rows):
    y=np.asarray([r["orgC_lab"] for r in rows],dtype=float)
    return {"n":len(rows),"range_pct":[float(y.min()),float(y.max())] if len(y) else None,
            "median_pct":float(np.median(y)) if len(y) else None,
            "above_pct":{str(t):int((y>t).sum()) for t in (4,8,15,25)}}


def summarize(records):
    raw=[r for r in records if usable_raw(r)]
    paired=[r for r in records if r["included"]]
    legacy=[r for r in raw if r["image_source"]=="without_gray"]
    gray=[r for r in records if r["image_source"]=="with_gray"]
    if any(r["image_source"]!="with_gray" for r in paired):
        raise ValueError("Legacy records cannot enter paired cohort")
    cohorts={"reviewed":records,"all_raw":raw,"paired":paired,
             "legacy_raw":legacy,"gray_source_raw":[r for r in raw if r["image_source"]=="with_gray"]}
    return {"status":"feature_extraction_completed","total_samples":len(records),
            "image_sources":dict(Counter(r["image_source"] for r in records)),
            "dispositions":dict(Counter(r["reason"] for r in records)),
            "dispositions_by_source":{s:dict(Counter(r["reason"] for r in records if r["image_source"]==s))
                                      for s in ("with_gray","without_gray")},
            "gray_calibration_status":dict(Counter((r.get("corrected") or {}).get("gray_calibration","unavailable") for r in gray)),
            "raw_warnings_nonexclusive":dict(Counter(w for r in records for w in (r.get("raw") or {}).get("warnings",[]))),
            "corrected_warnings_nonexclusive":dict(Counter(w for r in gray for w in (r.get("corrected") or {}).get("warnings",[]))),
            "cohorts":{name:{**target_distribution(rows),"groups":len({r["group_id"] for r in rows}),
                             "historical_test_n":sum(r["historical_test"] for r in rows)}
                       for name,rows in cohorts.items()},
            "grouping":"sample_level" if all(r["sample_id"]==r["group_id"] for r in records) else "operator_supplied_groups",
            "limitations":["Operator confirms identities, laboratory organic carbon mass percent and scientific grouping.",
                           "Legacy photographs processed raw only; successful paired correction requires current service QC.",
                           "Historical test membership is descriptive, not independent validation.",
                           "Feature extraction only; no model training, prediction uncertainty or deployment."]}
