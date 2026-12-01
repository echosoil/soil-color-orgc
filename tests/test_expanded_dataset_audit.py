import importlib.util
from pathlib import Path

MODULE=Path(__file__).resolve().parents[1]/"scripts"/"audit_expanded_soilvision_dataset.py"
spec=importlib.util.spec_from_file_location("expanded_audit",MODULE)
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def lab(code,y,missing=False):
    return {"id":code,"orgC_lab":y,"target_missing":missing}


def photo(source="with_gray"):
    return {"path":"/private/photo.jpg","source":source}


def test_conflicts_are_not_resolved_automatically():
    labs={"ABCD":[lab("ABCD-1234",1),lab("ABCD-1234",4)],
          "EFGH":[lab("EFGH-1234",2),lab("EFGH-5678",2)],
          "IJKL":[lab("IJKL-1234",3),lab("IJKL-1234",3)]}
    images={k:[photo()] for k in labs}
    proposals,rows=audit.build_audit(labs,images,{"ABCD":1},{"ABCD":4}, {"ABCD"})
    assert [r["sample_id"] for r in proposals]==["IJKL-1234"]
    assert proposals[0]["group_id"]=="" and proposals[0]["reviewed"]==""
    assert "conflicting_lab_targets" in rows[0]["flags"]
    assert "historical_recent_target_changed" in rows[0]["flags"]
    assert "multiple_full_lab_ids" in rows[1]["flags"]


def test_legacy_and_multiple_photos():
    labs={"ABCD":[lab("ABCD",1)],"EFGH":[lab("EFGH",2)]}
    proposals,rows=audit.build_audit(labs,{"ABCD":[photo("without_gray")],
                                         "EFGH":[photo(),photo("without_gray")]},{},{},set())
    assert proposals[0]["image_source"]=="without_gray"
    assert "multiple_photo_candidates" in rows[1]["flags"]
    assert len(proposals)==1


def test_missing_target_vs_invalid():
    labs={"ABCD":[lab("ABCD",1),lab("ABCD",None,True)],
          "EFGH":[lab("EFGH",2),lab("EFGH",None)]}
    proposals,rows=audit.build_audit(labs,{k:[photo()] for k in labs},{},{},set())
    assert len(proposals)==1
    assert "invalid_lab_target" in rows[1]["flags"]


def test_code_and_target():
    assert audit.code(" abcd-1234 ")=="ABCD"
    assert audit.code("abcde") is None
    assert audit.target(float("inf")) is None
    assert audit.target(-1) is None
    assert audit.target(0)==0
