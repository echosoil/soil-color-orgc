import importlib.util
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from assess_soilvision_operations import config_checks,evaluate_round
from benchmark_soilvision_soc import summarize,valid_result


def test_overload_not_success():
    r={"offered":20,"status_counts":{"200":10,"503":10}}
    assert evaluate_round(r,2)=="FAIL"
    assert evaluate_round(r,8)=="PASS"
    assert evaluate_round({"offered":20,"status_counts":{"503":20}},8)=="FAIL"
    assert evaluate_round({"offered":20,"status_counts":{"200":19,"invalid_result":1}},8)=="FAIL"


def test_latency_only_success():
    r=summarize([("200","basic",.2),("503","basic",.001),("200","enhanced",.4)],1)
    assert r["success_mean_seconds"]==.30000000000000004 or abs(r["success_mean_seconds"]-.3)<1e-12
    assert r["success_per_second"]==2
    assert r["by_mode"]["basic"]["offered"]==2
    assert r["by_mode"]["basic"]["succeeded"]==1


def test_scientific_response():
    data={"lab":[40,3,20],"carbon_proxy":None,"carbon":{"status":"experimental","release_id":"test",
          "mode":"basic","fallback_reason":"texture_not_provided","feature_source":"raw_lab",
          "independent_validation":False,"soc_pct":2.,
          "soc_intervals":{"standard_90":{"lower_pct":0.,"upper_pct":7.}}}}
    assert valid_result(data,"basic","test")
    assert not valid_result(data,"enhanced","test")
    data["carbon"]["soc_pct"]=float("nan")
    assert not valid_result(data,"basic","test")
