import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("resolution",Path(__file__).resolve().parents[1]/"scripts/resolve_expanded_soilvision_dataset.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def source(ident,value,file):
    return {"id":ident,"orgC_lab":value,"source_file":file,"source_sheet":"Sheet1","row_ordinal_after_blank_row_removal":1}


def item(flags,values=(2,2),ids=("ABCD","ABCD-1234"),both=False):
    photos=[{"source":"with_gray","path":"/private/gray.jpg"}]
    if both:
        photos.append({"source":"without_gray","path":"/private/raw.jpg"})
    return {"code":"ABCD","flags":flags,"lab_records":[source(ids[0],values[0],"a.xlsx"),source(ids[1],values[1],"b.xlsx")],
            "photo_candidates":photos,"historical_test":True}


def test_alias_requires_ack():
    r=item(["multiple_full_lab_ids"])
    assert not mod.resolve([r])[0]
    rows,prov,excluded=mod.resolve([r],alias=True)
    assert not excluded and rows[0]["sample_id"]=="ABCD-1234"
    assert rows[0]["group_id"]==rows[0]["reviewed"]==""
    assert rows[0]["historical_test"] is True


def test_distinct_suffixes_not_resolved():
    r=item(["multiple_full_lab_ids"],ids=("ABCD-1234","ABCD-5678"))
    assert not mod.resolve([r],alias=True)[0]


def test_predefined_photo_policy():
    r=item(["multiple_full_lab_ids","multiple_photo_candidates"],both=True)
    assert not mod.resolve([r],alias=True)[0]
    rows,prov,_=mod.resolve([r],alias=True,prefer_gray=True)
    assert rows[0]["image_source"]=="with_gray"
    assert len(prov[0]["all_photo_candidates"])==2


def test_disputed_target_requires_source_and_reason():
    r=item(["multiple_full_lab_ids","conflicting_lab_targets","historical_recent_target_changed"],values=(2,4))
    assert not mod.resolve([r],alias=True)[0]
    rows,prov,excluded=mod.resolve([r],alias=True,decisions={"ABCD":(("b.xlsx","Sheet1","1"),"verified lab correction")})
    assert not excluded and rows[0]["orgC_lab"]==4
    assert prov[0]["target_selection_reason"]=="verified lab correction"
    with pytest.raises(ValueError):
        mod.resolve([r],alias=True,decisions={"ABCD":(("wrong.xlsx","Sheet1","1"),"test")})
