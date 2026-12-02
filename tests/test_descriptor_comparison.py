import numpy as np
import pandas as pd
import pytest

from soil_color_orgc import descriptor_comparison as dc


def fixture():
    rng=np.random.default_rng(42)
    records=[]; matches=[]; prior=[]
    for i in range(50):
        ident=str(i)
        lab=rng.uniform([25,5,10],[70,20,35])
        structure=["compact","friable"][i%2]
        texture=["sandy","silty","other"][(i//2)%3]
        y=float(5-.04*lab[0]+(3 if texture=="other" else 0)+(2 if structure=="friable" else 0))
        meta={"sample_id":ident,"group_id":ident,"orgC_lab":y,"image_source":"with_gray"}
        records.append({**meta,"image_sha256":ident,
                        "raw":{"lab":lab.tolist(),"warnings":[],"method_version":"soil-colour-v2-preview"},
                        "orgC_CS":"ignored"})
        matches.append({**meta,dc.STRUCTURE:structure,dc.TEXTURE:texture,
                        "field_status":{f:"available" for f in dc.FIELDS},
                        "match_status":"exact_full","matched_ids":[ident],"organic_carbon_pct":"ignored"})
        prior.append({**meta,"fold":i%5+1,"raw_polynomial_ridge":"ignored"})
    return records,matches,prior


def test_additive_encoding_and_unseen_category():
    x=pd.DataFrame({"L":[40,50,60],"a":[10,12,15],"b":[20,25,30],
                    dc.STRUCTURE:["compact","friable","compact"],
                    dc.TEXTURE:["sandy","silty","sandy"]})
    m,_=dc.candidate(dc.MODES["lab_texture_structure"],"ridge")
    m.set_params(features__lab__polynomial__degree=2)
    m.fit(x,[1.,2.,3.])
    transform=m.named_steps["features"]
    assert transform.transform(x).shape==(3,13)  # 9 Lab terms plus 4 indicators
    new=x.iloc[[0]].copy()
    new[dc.TEXTURE]="other"
    encoded=transform.transform(new)
    # Category order is structure, texture; unknown texture contributes zero.
    assert np.all(encoded[0,-2:]==0)
    assert np.isfinite(m.predict(new)).all()


def test_matched_ablation(monkeypatch):
    monkeypatch.setattr(dc,"ALPHAS",(.1,))
    records,matches,prior=fixture()
    matches[-1][dc.TEXTURE]=None
    matches[-1]["field_status"][dc.TEXTURE]="missing"
    s,p=dc.evaluate_descriptors(records,matches,prior)
    assert s["n"]==49 and s["excluded_incomplete_n"]==1
    assert len(s["models"])==16 and len(p)==49
    assert s["citizen_som_used"] is False
    assert s["models"]["lab_texture_structure_ridge"]["mae_pct_points"] < s["models"]["lab_ridge"]["mae_pct_points"]
    assert len(s["models"]["lab_ridge"]["inner_choices"])==5
    d=s["paired_differences"]["lab_texture_structure_ridge_vs_lab_ridge"]
    assert d["wins"]+d["ties"]+d["losses"]==49
    assert all(r["fold"]==prior[int(r["sample_id"])]["fold"] for r in p)
    # Neither stale prediction values nor citizen SOM can affect results.
    for r in records:
        r["orgC_CS"]=999
    for r in matches:
        r["organic_carbon_pct"]=999
    for r in prior:
        r["raw_polynomial_ridge"]=-999
    assert dc.evaluate_descriptors(records,matches,prior)[0]==s


def test_reject_leakage_and_mismatch():
    records,matches,prior=fixture()
    for rows in (records,matches,prior):
        rows[1]["group_id"]=rows[0]["group_id"]
    with pytest.raises(ValueError,match="Group leakage"):
        dc.common_cohort(records,matches,prior)
    records,matches,prior=fixture()
    matches[0]["orgC_lab"]+=1
    with pytest.raises(ValueError,match="mismatch"):
        dc.common_cohort(records,matches,prior)


def test_reject_unreviewed_match():
    records,matches,prior=fixture()
    matches[0]["match_status"]="unique_full_candidate_requires_review"
    with pytest.raises(ValueError,match="approved identity"):
        dc.common_cohort(records,matches,prior)
