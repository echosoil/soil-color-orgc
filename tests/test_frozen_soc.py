import json
import hashlib

import numpy as np
import pytest

from soil_color_orgc import frozen_soc as rt
from soil_color_orgc import package_soc as pk
from soil_color_orgc import descriptor_comparison as dc


def fixture():
    rng=np.random.default_rng(42)
    records=[]; matches=[]; prior=[]
    for i in range(160):
        ident=str(i)
        lab=rng.uniform([25,5,10],[70,20,35])
        tex=["sandy","silty","sandy loam"][i%3]
        y=float(5-.04*lab[0]+(2 if tex=="silty" else 0)+rng.uniform(0,1))
        meta={"sample_id":ident,"group_id":ident,"orgC_lab":y,"image_source":"with_gray"}
        records.append({**meta,"image_sha256":ident,
                        "raw":{"lab":lab.tolist(),"warnings":[],"method_version":rt.METHOD_VERSION},
                        "orgC_CS":"ignored"})
        matches.append({**meta,dc.STRUCTURE:"intact",dc.TEXTURE:tex,
                        "field_status":{f:"available" for f in dc.FIELDS},
                        "match_status":"exact_full","matched_ids":[ident]})
        prior.append({**meta,"fold":i%5+1})
    return records,matches,prior


def test_package_roundtrip_and_routing(tmp_path,monkeypatch):
    monkeypatch.setattr(dc,"ALPHAS",(.1,))
    records,matches,prior=fixture()
    models,s,p=pk.package(records,matches,prior,reference_sha256="ref",provenance={"revision":"test"})
    assert s["independent_validation"] is False
    assert s["citizen_som_used"] is False
    assert not set(p["basic"]["training_group_ids"])&set(p["enhanced"]["calibration_group_ids"])
    assert not set(p["enhanced"]["training_group_ids"])&set(p["basic"]["calibration_group_ids"])
    loaded={}
    for k,m in models.items():
        payload=pk.canonical(m)
        path=tmp_path/(k+".json")
        path.write_bytes(payload)
        loaded[k]=rt.load_model(path,hashlib.sha256(payload).hexdigest())
        assert s["models"][k]["portable_parity_max_abs_delta_pp"]<1e-8
        with pytest.raises(ValueError,match="SHA-256"):
            rt.load_model(path,"0"*64)
    basic,enhanced=loaded["basic"],loaded["enhanced"]
    assert rt.predict(basic,enhanced,[40,10,20])["mode"]=="basic"
    assert rt.predict(basic,enhanced,[40,10,20]," SILTY ")["mode"]=="enhanced"
    assert rt.predict(basic,enhanced,[40,10,20],"unknown")["fallback_reason"]=="texture_unseen"
    result=rt.predict(basic,enhanced,[40,10,20],"silty")
    assert result["som_pct"]==pytest.approx(result["soc_pct"]*1.724)
    assert result["soc_intervals"]["standard_90"]["method"]=="prediction_scaled"
    assert rt.predict(basic,enhanced,[40,10,20])["soc_intervals"]["standard_90"]["method"]=="absolute"
    with pytest.raises(ValueError):
        rt.predict(basic,enhanced,[float("nan"),10,20])
    bad=json.loads(pk.canonical(basic))
    bad["regression"]["scale"][0]=0
    with pytest.raises(ValueError,match="positive"):
        rt.validate(bad)


def test_calibration_targets_do_not_change_regression(monkeypatch):
    monkeypatch.setattr(dc,"ALPHAS",(.1,))
    records,matches,prior=fixture()
    rows=pk.cohorts(records,matches,prior)["basic"]
    train,cal=pk.partitions(rows)
    m,_,_=pk.fit_one(rows,"basic",train,cal,reference_sha256="ref",release_id="test")
    for r in rows:
        if r["group_id"] in cal:
            r["orgC_lab"]+=10
    other,_,_=pk.fit_one(rows,"basic",train,cal,reference_sha256="ref",release_id="test")
    assert other["regression"]==m["regression"]
    assert other["domain"]==m["domain"]
    assert other["intervals"]!=m["intervals"]
