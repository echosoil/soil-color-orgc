import numpy as np
import pandas as pd
import pytest

from soil_color_orgc import descriptor_uncertainty as du
from soil_color_orgc import descriptor_comparison as dc


def test_asymmetric_tail_budget_and_physical_fallback():
    p=np.full(100,5.)
    y=np.linspace(0,20,100)
    groups=np.arange(100)
    q=du.interval_parameters(y,p,groups,.9,"asymmetric_upper")
    assert q["lower_tail_alpha"]==pytest.approx(.075)
    assert q["upper_tail_alpha"]==pytest.approx(.025)
    lo,hi=du.bounds(p,q,"asymmetric_upper")
    assert np.all(lo<=p) and np.all(p<=hi) and np.all(hi<=100)
    q=du.interval_parameters(y[:20],p[:20],groups[:20],.95,"asymmetric_upper")
    assert q["upper_q"] is None
    assert np.all(du.bounds(p[:20],q,"asymmetric_upper")[1]==100)


def test_group_max_one_sided():
    p=np.full(100,5.)
    y=np.tile([0.,15.],50)
    groups=np.repeat(np.arange(50),2)
    q=du.interval_parameters(y,p,groups,.9,"asymmetric_upper")
    assert q["lower_q"]==5 and q["upper_q"]==10


def test_domain_support_and_unseen():
    rng=np.random.default_rng(42)
    x=rng.normal(size=(100,3))
    texture=np.array(["sandy"]*100,dtype=object)
    texture[0]="rare"
    texture[90]="rare"
    texture[91]="unseen"
    d=du.domain(x,texture,np.arange(100),np.arange(60),np.arange(60,90),np.arange(90,100))
    assert d["texture_state"][:2]==["low_texture_support","unseen_texture"]
    assert d["texture_support"][:2]==[1,0]
    assert np.isnan(d["texture_distance"][:2]).all()


def test_matched_partitions_and_nested_bounds(monkeypatch):
    # Smaller grid for integration test; actual CLI uses full grid.
    monkeypatch.setattr(dc,"ALPHAS",(.1,))
    rng=np.random.default_rng(42)
    records=[]; matches=[]; prior=[]
    for i in range(150):
        ident=str(i)
        lab=rng.uniform([25,5,10],[70,20,35])
        tex=["sandy","silty","other"][i%3]
        y=float(5-.04*lab[0]+(2 if tex=="other" else 0)+rng.uniform(0,1))
        meta={"sample_id":ident,"group_id":ident,"orgC_lab":y,"image_source":"with_gray"}
        records.append({**meta,"image_sha256":ident,
                        "raw":{"lab":lab.tolist(),"warnings":[],"method_version":"soil-colour-v2-preview"},
                        "orgC_CS":"ignored"})
        matches.append({**meta,dc.STRUCTURE:"intact",dc.TEXTURE:tex,
                        "field_status":{f:"available" for f in dc.FIELDS},
                        "match_status":"exact_full","matched_ids":[ident]})
        prior.append({**meta,"fold":i%5+1,"raw_polynomial_ridge":"ignored"})
    s,p=du.evaluate_descriptor_uncertainty(records,matches,prior)
    assert s["n"]==150 and len(s["models"])==4
    assert s["citizen_som_used"] is False and s["structure_used"] is False
    for fold in p["partitions"]:
        tr,ca,te=(set(fold[k]) for k in ("train_sample_ids","calibration_sample_ids","test_sample_ids"))
        assert not tr&ca and not tr&te and not ca&te and len(tr|ca|te)==150
    for row in p["predictions"]:
        for model in row["models"].values():
            for levels in model["intervals"].values():
                old=(100,0)
                for level in ("0.8","0.9","0.95"):
                    lo,hi=levels[level]
                    assert 0<=lo<=model["predicted_soc_pct"]<=hi<=100
                    assert lo<=old[0] and hi>=old[1]
                    old=(lo,hi)
    # Structure changes cannot affect fitted models or applicability.
    for r in matches:
        r[dc.STRUCTURE]="compact"
        r["organic_carbon_pct"]=99
    for r in records:
        r["orgC_CS"]=999
    for r in prior:
        r["raw_polynomial_ridge"]=-999
    assert du.evaluate_descriptor_uncertainty(records,matches,prior)[0]==s
