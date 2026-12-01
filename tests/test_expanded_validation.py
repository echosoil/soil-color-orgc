import csv
import json
from pathlib import Path

import pytest

from soil_color_orgc import validation
from soil_color_orgc.expanded_validation import read_reviewed_manifest, summarize


def test_source_specific_extraction(tmp_path,monkeypatch):
    calls=[]
    def analyze(im,ref,roi=None,gray=False,gray_roi=None):
        calls.append(gray)
        return {"lab":[40,10,20],"warnings":[],"gray_calibration":"applied" if gray else "not_requested",
                "method_version":"soil-colour-v2-preview"}
    monkeypatch.setattr(validation,"analyze_image",analyze)
    monkeypatch.setattr(validation,"decode_image",lambda *a:(None,{}))
    rows=[]
    for i,source in enumerate(("without_gray","with_gray")):
        path=tmp_path/f"{i}.jpg"
        path.write_bytes(bytes([i]))
        rows.append({"sample_id":str(i),"group_id":str(i),"orgC_lab":2.,
                     "image_path":path,"soil_roi":None,"gray_roi":None,
                     "image_source":source,"historical_test":False})
    records=validation.extract_pairs(rows,None)
    assert calls==[False,False,True]
    assert records[0]["corrected"] is None and not records[0]["included"]
    assert records[1]["included"]
    assert summarize(records)["cohorts"]["all_raw"]["n"]==2
    assert summarize(records)["cohorts"]["paired"]["n"]==1
    assert summarize(records)["cohorts"]["legacy_raw"]["n"]==1


def test_review_manifest_matches_provenance(tmp_path):
    path=tmp_path/"review.csv"
    photo=tmp_path/"photo.jpg"
    original={"sample_id":"ABCD-1234","selected_photo":{"path":str(photo),"source":"without_gray"},
              "selected_lab_record":{"orgC_lab":2.},"historical_test":False}
    (tmp_path/"resolution-provenance.local.json").write_text(json.dumps([original]))
    (tmp_path/"resolution-summary.json").write_text(json.dumps({"resolved_unreviewed_candidates":1,"audit_sha256":"test"}))
    fields=["sample_id","group_id","image_path","orgC_lab","soil_roi","gray_roi","image_source","reviewed","historical_test"]
    row=dict(zip(fields,["ABCD-1234","site1",str(photo),2.,"","","without_gray","yes","False"]))
    def save():
        with path.open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=fields)
            writer.writeheader()
            writer.writerow(row)
    save()
    rows,prov=read_reviewed_manifest(path,tmp_path)
    assert rows[0]["group_id"]=="site1" and not rows[0]["historical_test"]
    assert prov["reviewed_subset_count"]==1
    row["reviewed"]=""
    save()
    with pytest.raises(ValueError,match="reviewed=yes"):
        read_reviewed_manifest(path,tmp_path)
    row["reviewed"]="yes"
    row["orgC_lab"]=3.
    save()
    with pytest.raises(ValueError,match="differs"):
        read_reviewed_manifest(path,tmp_path)
