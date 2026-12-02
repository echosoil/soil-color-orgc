import numpy as np
import pytest
from soil_color_orgc.hybrid_comparison import evaluate_hybrid, paired_difference


def fixture():
    rng=np.random.default_rng(42)
    records=[]; common=[]
    for i in range(30):
        lab=rng.uniform([25,5,10],[70,20,35])
        som=float(rng.uniform(1,8))
        y=float(5-.04*lab[0]+som/3)
        ident=str(i)
        records.append({"sample_id":ident,"group_id":ident,"orgC_lab":y,"image_source":"with_gray",
                        "raw":{"lab":lab.tolist(),"warnings":[],"method_version":"soil-colour-v2-preview"}})
        common.append({"sample_id":ident,"group_id":ident,"fold":i%5+1,"orgC_lab":y,"image_source":"with_gray",
                       "citizen_reported_pct":som,"citizen_reported_quantity":"SOM","citizen_soc_pct":som/1.724,
                       "heuristic":3.0,"raw_polynomial_ridge":99.0,"raw_log_polynomial_ridge":99.0})
    return records,common


def test_matched_nested_experiment():
    records,common=fixture()
    s,p=evaluate_hybrid(records,common,quantity="SOM",factors=[1.724,2.0])
    assert s["n"]==30 and s["fold_sizes"]==[6]*5
    assert len(s["models"])==13 and len(p)==2
    assert s["models"]["hybrid_linear"]["mae_pct_points"]<1e-9
    assert s["models"]["image_linear"]["mae_pct_points"]>0
    assert [r["fold"] for r in p[0]["predictions"]]==[r["fold"] for r in common]
    assert p[0]["predictions"][0]["citizen_unfitted"]==pytest.approx(common[0]["citizen_reported_pct"]/1.724)
    assert p[1]["predictions"][0]["citizen_unfitted"]==pytest.approx(common[0]["citizen_reported_pct"]/2)
    assert all(len(s["models"][key]["inner_choices"])==5 for key in ("image_polynomial_ridge","hybrid_log_polynomial_ridge"))
    assert s["paired_differences"]["hybrid_linear_vs_image_linear"]["wins"]==30


def test_group_leakage_rejected():
    records,common=fixture()
    records[1]["group_id"]=common[1]["group_id"]=common[0]["group_id"]
    with pytest.raises(ValueError,match="Group leakage"):
        evaluate_hybrid(records,common,quantity="SOM",factors=[1.724])


def test_target_mismatch_rejected():
    records,common=fixture()
    common[0]["orgC_lab"]+=1
    with pytest.raises(ValueError,match="metadata mismatch"):
        evaluate_hybrid(records,common,quantity="SOM",factors=[1.724])


def test_paired_difference():
    result=paired_difference(np.array([1.,2.,3.]),np.array([1.,3.,5.]),np.array([2.,1.,3.]))
    assert result["wins"]==result["ties"]==result["losses"]==1
