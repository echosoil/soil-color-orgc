import numpy as np
import pytest
from sklearn.linear_model import Ridge

from soil_color_orgc import uncertainty as u


def fixture():
    rng=np.random.default_rng(42)
    records=[]; prior=[]
    for i in range(150):
        lab=rng.uniform([25,5,10],[70,20,35])
        y=float(5-.04*lab[0]+rng.uniform(0,2))
        ident=str(i)
        records.append({"sample_id":ident,"group_id":ident,"orgC_lab":y,
                        "image_sha256":ident,"image_source":"with_gray" if i%2 else "without_gray",
                        "raw":{"lab":lab.tolist(),"warnings":[],"method_version":"soil-colour-v2-preview"},
                        "orgC_CS":"must never be read"})
        prior.append({"sample_id":ident,"group_id":ident,"orgC_lab":y,"fold":i%5+1,
                      "raw_polynomial_ridge":"must never be read"})
    return records,prior


def test_finite_sample_quantile():
    assert u.conformal_quantile(np.arange(19),.95)==18
    assert u.conformal_quantile(np.arange(20),.8)==16
    with pytest.raises(ValueError,match="Insufficient"):
        u.conformal_quantile(np.arange(18),.95)


def test_group_max():
    assert np.array_equal(u.group_max(np.array([1.,4.,2.]),np.array(["a","a","b"])),[4,2])


def test_evaluation_and_partitions(monkeypatch):
    # Keep unit tests fast; production uses the original polynomial candidate grid.
    monkeypatch.setattr(u,"candidates",lambda:{m:(Ridge(),{"alpha":[.1,1.]}) for m in u.MODELS})
    records,prior=fixture()
    s,p=u.evaluate_uncertainty(records,prior)
    assert s["n"]==150 and s["citizen_data_used"] is False
    assert len(p["predictions"])==150
    for fold in p["partitions"]:
        tr,ca,te=(set(fold[k]) for k in ("train_sample_ids","calibration_sample_ids","test_sample_ids"))
        assert not tr&ca and not tr&te and not ca&te
        assert len(tr|ca|te)==150
    for r in p["predictions"]:
        for m in r["models"].values():
            for levels in m["intervals"].values():
                old=(100,0)
                for level in ("0.8","0.9","0.95"):
                    lo,hi=levels[level]
                    assert 0<=lo<=m["predicted_soc_pct"]<=hi<=100
                    assert lo<=old[0] and hi>=old[1]
                    old=(lo,hi)
    for m in s["models"].values():
        assert 0<=m["intervals"]["absolute"]["0.9"]["coverage"]<=1
    # Change citizen input and stale prior prediction values: result must be identical.
    for r in records:
        r["orgC_CS"]=999
    for r in prior:
        r["raw_polynomial_ridge"]=-999
    assert u.evaluate_uncertainty(records,prior)[0]==s


def test_leakage_and_identity_rejected():
    records,prior=fixture()
    records[1]["group_id"]=prior[1]["group_id"]=records[0]["group_id"]
    with pytest.raises(ValueError,match="Group leakage"):
        u.evaluate_uncertainty(records,prior)
    records,prior=fixture()
    prior[0]["orgC_lab"]+=1
    with pytest.raises(ValueError,match="mismatch"):
        u.evaluate_uncertainty(records,prior)
