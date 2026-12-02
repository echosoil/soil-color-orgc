"""Audit canonical sample descriptors against reviewed raw-feature identities."""
from collections import Counter, defaultdict
import csv
import math
import re
import unicodedata

import numpy as np

from .model_comparison import usable_raw

FIELDS=("soil_structure_en","soil_texture_en")
QR=re.compile(r"[A-Z]{4}(?:-\d+)?")
MISSING={"","unknown","n/a","na","null","nan","not available","not provided","unspecified","-"}


def qr(value):
    v=str(value).strip().upper()
    return v if QR.fullmatch(v) else None


def normalize(value):
    v=" ".join(unicodedata.normalize("NFKC",value).casefold().split())
    return None if v in MISSING else v


def read_descriptors(path):
    """Retain only the three allowed columns; reject malformed CSV rows."""
    by_id=defaultdict(list)
    counts=Counter()
    with open(path,encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f,strict=True)
        header=next(reader,[])
        required=("sample_id",*FIELDS)
        if any(header.count(k)!=1 for k in required):
            raise ValueError("CSV requires exactly one of each selected column")
        indexes=[header.index(k) for k in required]
        for ordinal,row in enumerate(reader,1):
            if not row:
                counts["blank_rows"]+=1
                continue
            if len(row)!=len(header):
                raise ValueError(f"CSV field count mismatch at data record {ordinal}")
            counts["source_rows"]+=1
            key=qr(row[indexes[0]])
            if key is None:
                counts["invalid_qr_rows"]+=1
                continue
            by_id[key].append({"record_ordinal":ordinal,
                               **{field:row[i] for field,i in zip(FIELDS,indexes[1:])}})
    counts["unique_valid_ids"]=len(by_id)
    counts["duplicate_id_count"]=sum(len(v)>1 for v in by_id.values())
    return dict(by_id),dict(counts)


def distribution(rows):
    y=np.asarray([r["orgC_lab"] for r in rows],dtype=float)
    return {"n":len(rows),"median_lab_soc_pct":float(np.median(y)) if len(y) else None,
            "mean_lab_soc_pct":float(y.mean()) if len(y) else None,
            "range_lab_soc_pct":[float(y.min()),float(y.max())] if len(y) else None,
            "above_pct":{str(t):int((y>t).sum()) for t in (4,8,15,25)}}


def audit_descriptors(records, provenance, source, *, approve_unique_full_for_bare=False):
    raw=[r for r in records if usable_raw(r)]
    prov={r["sample_id"]:r for r in provenance}
    if len(prov)!=len(provenance):
        raise ValueError("Duplicate resolution identity")
    ids=[qr(r["sample_id"]) for r in raw]
    if not raw or None in ids or len(set(ids))!=len(ids) or len({i[:4] for i in ids})!=len(ids):
        raise ValueError("Invalid or ambiguous reviewed QR identities")
    prefixes=defaultdict(set)
    for ident in source:
        prefixes[ident[:4]].add(ident)
    rows=[]
    for r,ident in zip(raw,ids):
        p=prov.get(r["sample_id"])
        if (p is None or p["code"]!=ident[:4]
                or float(p["selected_lab_record"]["orgC_lab"])!=float(r["orgC_lab"])
                or p["selected_photo"]["source"]!=r["image_source"]
                or not math.isfinite(float(r["orgC_lab"])) or not 0<=float(r["orgC_lab"])<=100
                or not r.get("group_id")
                or r["raw"].get("method_version")!="soil-colour-v2-preview"):
            raise ValueError("Reviewed raw feature differs from resolution provenance")
        bare=ident[:4]
        known={qr(a["id"]) for a in p["all_lab_records"]}
        if None in known or ident not in known or any(k[:4]!=bare for k in known):
            raise ValueError("Invalid audited lab identities")
        known_full=known-{bare}
        available=prefixes.get(bare,set())
        full=available-{bare}
        approved_alias="approved_bare_to_single_full_id" in p["resolved_flags"]
        selected=[]
        if ident!=bare:
            if known_full!={ident}:
                raise ValueError("Ambiguous audited full identity")
            if ident in source:
                selected=[ident]
                status="exact_full"
                if approved_alias and bare in known and bare in available and full=={ident}:
                    selected.append(bare)
                    status="exact_full_plus_approved_bare"
            elif full:
                status="different_full_id"
            elif approved_alias and bare in known and bare in available:
                selected=[bare]
                status="approved_bare_alias"
            elif bare in available:
                status="unapproved_bare_alias"
            else:
                status="no_match"
        else:
            if known_full:
                raise ValueError("Bare reviewed identity has audited full suffix")
            if len(full)>1:
                status="ambiguous_full_candidates"
            elif len(full)==1:
                if approve_unique_full_for_bare:
                    selected=sorted(available)
                    status="operator_approved_unique_full_for_bare"
                else:
                    status="unique_full_candidate_requires_review"
            elif bare in available:
                selected=[bare]
                status="exact_bare"
            else:
                status="no_match"
        selected_rows=[a for key in selected for a in source[key]]
        out={"sample_id":r["sample_id"],"group_id":r["group_id"],"orgC_lab":float(r["orgC_lab"]),
             "image_source":r["image_source"],"match_status":status,"matched_ids":selected,
             "candidate_ids":sorted(available),"source_rows":selected_rows,"field_status":{}}
        for field in FIELDS:
            vals={normalize(a[field]) for a in selected_rows}-{None}
            out[field]=next(iter(vals)) if len(vals)==1 else None
            out["field_status"][field]=("conflict" if len(vals)>1 else "available" if vals else
                                         "missing" if selected else "unmatched")
        rows.append(out)
    cohorts={"all_raw":rows,"matched":[r for r in rows if r["matched_ids"]],
             "structure_available":[r for r in rows if r[FIELDS[0]] is not None],
             "texture_available":[r for r in rows if r[FIELDS[1]] is not None],
             "both_available":[r for r in rows if all(r[f] is not None for f in FIELDS)],
             "neither_available":[r for r in rows if all(r[f] is None for f in FIELDS)]}
    category_stats={}
    for f in FIELDS:
        cats=defaultdict(list)
        for r in rows:
            if r[f] is not None:
                cats[r[f]].append(r)
        category_stats[f]={k:distribution(v) for k,v in sorted(cats.items())}
    combos=Counter((r[FIELDS[0]],r[FIELDS[1]]) for r in cohorts["both_available"])
    summary={"status":"descriptor_audit_completed","source_columns":["sample_id",*FIELDS],
             "target":"orgC_lab","citizen_som_used":False,"n":len(rows),
             "match_status":dict(Counter(r["match_status"] for r in rows)),
             "field_status":{f:dict(Counter(r["field_status"][f] for r in rows)) for f in FIELDS},
             "cohorts":{k:{**distribution(v),"image_sources":dict(Counter(r["image_source"] for r in v))}
                        for k,v in cohorts.items()},
             "categories":category_stats,
             "joint_category_counts":[{FIELDS[0]:a,FIELDS[1]:b,"n":n} for (a,b),n in sorted(combos.items())],
             "policy":{"unique_full_for_bare_approved":approve_unique_full_for_bare,
                       "normalization":"Unicode NFKC, casefold, whitespace; explicit missing tokens only",
                       "duplicate_values":"agreeing nonempty values only; conflict excludes affected field"},
             "limitations":["Audit only; no model training or category regrouping.",
                            "Exact full QR matches take precedence over other full IDs; never substitute a different suffix.",
                            "Bare-to-new-full aliases require explicit operator approval and unique source suffix.",
                            "English labels may contain free text or imperfect translations; review categories before fitting.",
                            "Category summaries use laboratory SOC for descriptive audit only; avoid target-guided regrouping before validation.",
                            "Confirm descriptors were recorded independently of laboratory SOC and will be available at inference time."]}
    return summary,rows
