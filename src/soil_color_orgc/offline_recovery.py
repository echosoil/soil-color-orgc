"""Offline-only recovery of oversized trusted legacy images."""
from collections import Counter
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image
from colour.difference import delta_E

from .analysis import analyze_image
from .image_processing import ensure_portrait_orientation, downscale_max_side
from .service_image import decode_image, _decode_bounded, MAX_BYTES, ImageRejected
from .validation import extract_pairs, file_digest, DuplicatePhoto
from .model_comparison import usable_raw

OFFLINE_BYTES = 64 * 1024 * 1024
OFFLINE_PIXELS = 60_000_000
OFFLINE_DIMENSION = 16000
MEDIA = {".jpg":"image/jpeg",".jpeg":"image/jpeg",".jfif":"image/jpeg",
         ".png":"image/png",".webp":"image/webp"}
DELTA_E_LIMIT = 1.0


def derivative(path):
    """Same colour conversion, orientation and spatial reduction as analysis."""
    path=Path(path)
    with path.open("rb") as f:
        payload=f.read(OFFLINE_BYTES+1)
    image,decoding=_decode_bounded(payload,MEDIA.get(path.suffix.lower(),""),
                                   OFFLINE_BYTES,OFFLINE_PIXELS,OFFLINE_DIMENSION)
    reduced=downscale_max_side(ensure_portrait_orientation(image),800)
    if min(reduced.shape[:2])<32:
        raise ImageRejected("image_too_small_after_resize")
    out=BytesIO()
    Image.fromarray(np.ascontiguousarray(reduced[...,::-1])).save(out,format="PNG")
    png=out.getvalue()
    # The derivative is already sRGB and oriented. No source metadata copied.
    decoded,_=decode_image(png,"image/png")
    if not np.array_equal(decoded,reduced):
        raise RuntimeError("Lossless derivative verification failed")
    return png,{"original_sha256":hashlib.sha256(payload).hexdigest(),
                "original_bytes":len(payload),"derived_sha256":hashlib.sha256(png).hexdigest(),
                "derived_bytes":len(png),"source_decoding":decoding,
                "derived_width":int(reduced.shape[1]),"derived_height":int(reduced.shape[0]),
                "preprocessing":"service_srgb_exif_portrait_inter_area_800_lossless_png"}


def control(row,reference,png):
    payload=row["image_path"].read_bytes()
    im,_=decode_image(payload,MEDIA.get(row["image_path"].suffix.lower(),""))
    transformed,_=decode_image(png,"image/png")
    a=analyze_image(im,reference,roi=row["soil_roi"])
    b=analyze_image(transformed,reference,roi=row["soil_roi"])
    if not usable_raw({"raw":a}):
        return None
    d=float(delta_E(a["lab"],b["lab"],method="CIE 2000")) if b["lab"] is not None else None
    passed=(usable_raw({"raw":b}) and d is not None and np.isfinite(d) and d<=DELTA_E_LIMIT
            and set(a["warnings"])==set(b["warnings"]) and a["munsell"]==b["munsell"])
    return {"sample_id":row["sample_id"],"delta_e_2000":d,"passed":bool(passed)}


def recover(rows,reference,out):
    """Use every directly eligible legacy control; never select using targets."""
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    originals={}
    seen=set()
    for r in rows:
        try:
            digest=file_digest(r["image_path"])
        except OSError:
            continue
        if digest in seen:
            raise DuplicatePhoto("Duplicate original image bytes")
        seen.add(digest)
        originals[r["sample_id"]]=digest
    controls=[]
    for r in rows:
        if r["image_source"]!="without_gray" or r["sample_id"] not in originals:
            continue
        if r["image_path"].stat().st_size>MAX_BYTES:
            continue
        try:
            png,meta=derivative(r["image_path"])
            if meta["original_sha256"]!=originals[r["sample_id"]]:
                raise RuntimeError("Original changed during recovery")
            result=control(r,reference,png)
            if result is not None:
                controls.append(result)
        except (OSError,ValueError,TypeError) as exc:
            controls.append({"sample_id":r["sample_id"],"delta_e_2000":None,
                             "passed":False,"error_type":type(exc).__name__})
    gate=len(controls)>=10 and all(c["passed"] for c in controls)
    summary={"control_n":len(controls),"control_passed":sum(c["passed"] for c in controls),
             "control_max_delta_e_2000":max((c["delta_e_2000"] for c in controls if c["delta_e_2000"] is not None),default=None),
             "control_delta_e_limit":DELTA_E_LIMIT,"control_gate_passed":gate,
             "offline_limits":{"bytes":OFFLINE_BYTES,"pixels":OFFLINE_PIXELS,"dimension":OFFLINE_DIMENSION}}
    if not gate:
        return None,summary,{"controls":controls,"recovery":[]}
    folder=out/"derivatives"
    folder.mkdir(mode=0o700)
    updated=[]
    recovered={}
    failures=[]
    for r in rows:
        copy=dict(r)
        updated.append(copy)
        if r["image_source"]!="without_gray" or r["sample_id"] not in originals:
            continue
        if r["image_path"].stat().st_size<=MAX_BYTES:
            continue
        try:
            png,meta=derivative(r["image_path"])
            if meta["original_sha256"]!=originals[r["sample_id"]]:
                raise RuntimeError("Original changed during recovery")
            dest=folder/(meta["original_sha256"]+".png")
            with dest.open("xb") as f:
                f.write(png)
            copy["image_path"]=dest
            recovered[r["sample_id"]]={**meta,"sample_id":r["sample_id"],
                                       "original_path":str(r["image_path"]),"derived_path":str(dest.resolve())}
        except (OSError,ValueError,TypeError) as exc:
            failures.append({"sample_id":r["sample_id"],"error_type":type(exc).__name__,"reason":str(exc)})
    records=extract_pairs(updated,reference)
    for r,original in zip(records,rows):
        key=r["sample_id"]
        digest=originals.get(key)
        if digest is not None and file_digest(original["image_path"])!=digest:
            raise RuntimeError("Original changed during recovery")
        if key in recovered:
            meta=recovered[key]
            if r.get("image_sha256")!=meta["derived_sha256"]:
                raise RuntimeError("Derived image hash mismatch")
            r["preprocessing"]=meta
        if digest is not None:
            r["original_image_sha256"]=digest
            if key not in recovered and r.get("image_sha256") not in (None,digest):
                raise RuntimeError("Original extraction hash mismatch")
    summary.update({"oversized_legacy_attempted":len(recovered)+len(failures),
                    "derivatives_created":len(recovered),"derivative_failures":len(failures),
                    "recovered_raw_eligible":sum(usable_raw(r) for r in records if r["sample_id"] in recovered),
                    "recovery_dispositions":dict(Counter(r["reason"] for r in records if r["sample_id"] in recovered))})
    return records,summary,{"controls":controls,"recovery":list(recovered.values()),"failures":failures}
