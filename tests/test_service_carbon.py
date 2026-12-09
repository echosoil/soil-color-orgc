"""Synthetic artifacts only; no private data or actual reference redistribution."""
from copy import deepcopy
import hashlib
import json
from io import BytesIO

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from soil_color_orgc import service_api
from soil_color_orgc import frozen_soc as rt
from soil_color_orgc.service_ops import PilotSettings
from soil_color_orgc.service_carbon import CarbonService


def artifact(mode,ref):
    enhanced=mode=="enhanced"
    cats=["other","sandy"] if enhanced else []
    return {"schema":rt.SCHEMA,"method_version":rt.METHOD_VERSION,
            "release_id":"soc-v1-experimental-0123456789abcdef","reference_sha256":ref,
            "mode":mode,"status":"experimental","target":"SOC","unit":"dry_soil_mass_percent",
            "som_factor":rt.SOM_FACTOR,"target_transform":"log1p","inverse_transform":"expm1_clipped_0_100",
            "predictors":["L","a","b"]+(["soil_texture_en"] if enhanced else []),
            "regression":{"degree":1,"powers":[[1,0,0],[0,1,0],[0,0,1]],
                          "mean":[40,0,20],"scale":[10,10,10],"coefficients":[.1,0,0]+([0,.1] if enhanced else []),
                          "intercept":1.,"alpha":.1,"categories":cats},
            "intervals":{"standard_90":{"method":rt.MODES[mode],"nominal_coverage":.9,"lower_q":2.,"upper_q":2.},
                         "research_95_upper":{"method":"asymmetric_upper","nominal_coverage":.95,"lower_q":2.,"upper_q":10.}},
            "domain":{"mean":[40,0,20],"scale":[10,10,10],"neighbors":5,"minimum_texture_groups":10,
                      "global_threshold":2.,"training_vectors":[[0,0,0]]*11,
                      "training_textures":["sandy"]*10+["other"] if enhanced else [],
                      "texture_group_counts":{"sandy":10,"other":1} if enhanced else {},
                      "texture_threshold":2. if enhanced else None}}


@pytest.fixture
def configured(tmp_path,monkeypatch):
    ref=tmp_path/"ref.csv"
    ref.write_text("h,V,C,X_D65,Y_D65,Z_D65\n10YR,3,4,0.15,0.14,0.07\n")
    digest=hashlib.sha256(ref.read_bytes()).hexdigest()
    monkeypatch.setenv("SOILVISION_SOC_ENABLED","true")
    monkeypatch.setenv("SOILVISION_SOC_RELEASE_ID","soc-v1-experimental-0123456789abcdef")
    for mode in ("basic","enhanced"):
        path=tmp_path/(mode+".json")
        payload=json.dumps(artifact(mode,digest)).encode()
        path.write_bytes(payload)
        monkeypatch.setenv("SOILVISION_SOC_"+mode.upper()+"_PATH",str(path))
        monkeypatch.setenv("SOILVISION_SOC_"+mode.upper()+"_SHA256",hashlib.sha256(payload).hexdigest())
    return ref


def image_bytes(color=(125,90,60)):
    buf=BytesIO()
    Image.new("RGB",(300,400),color).save(buf,format="PNG")
    return buf.getvalue()


def upload(client,query="",color=(125,90,60),headers=None):
    return client.post("/api/v1/analyze"+query,content=image_bytes(color),
                       headers={"Content-Type":"image/png",**(headers or {})})


def test_opt_in_and_routes(configured):
    with TestClient(service_api.create_app(configured,PilotSettings("local"))) as c:
        metadata=c.get("/api/v1/models").json()
        assert metadata["carbon_prediction"]=="experimental"
        assert metadata["carbon_supported_textures"]==["sandy"]
        assert "carbon" not in upload(c).json()
        for query,mode,reason in [("?carbon=true","basic","texture_not_provided"),
                                  ("?carbon=true&texture=sandy","enhanced",None),
                                  ("?carbon=true&texture=other","basic","texture_low_support"),
                                  ("?carbon=true&texture=private-query","basic","texture_unseen")]:
            r=upload(c,query)
            assert r.status_code==200,r.text
            assert r.json()["carbon_proxy"] is None
            value=r.json()["carbon"]
            assert value["status"]=="experimental" and value["mode"]==mode
            assert value["fallback_reason"]==reason
            assert value["feature_source"]=="raw_lab"
            assert value["som_pct"]==pytest.approx(value["soc_pct"]*1.724)
            assert "private-query" not in r.text
        bad=upload(c,"?carbon=true",(255,255,255)).json()["carbon"]
        assert bad["status"]=="withheld"
        assert "soc_pct" not in bad
        metrics=c.get("/ops/metrics").json()["carbon"]
        assert sum(v["requests"] for v in metrics)==5
        assert "private-query" not in json.dumps(metrics)


def test_gray_path_uses_raw(configured,monkeypatch):
    original=service_api.analyze_image
    def corrected(image,reference,**kwargs):
        result=original(image,reference,roi=kwargs.get("roi"),gray=False)
        if kwargs.get("gray"):
            result["lab"]=(70.,10.,10.)
            result["gray_calibration"]="applied"
        return result
    monkeypatch.setattr(service_api,"analyze_image",corrected)
    with TestClient(service_api.create_app(configured,PilotSettings("local"))) as c:
        raw=upload(c,"?carbon=true").json()
        gray=upload(c,"?carbon=true&gray=true").json()
        assert raw["lab"]!=gray["lab"]
        assert raw["carbon"]==gray["carbon"]


@pytest.mark.parametrize("failure,reason",[
    ("digest","artifact_verification_failed"),("reference","artifact_incompatible"),
    ("release","artifact_incompatible"),("missing","artifact_verification_failed"),
    ("toggle","invalid_configuration")])
def test_bad_configuration_preserves_colour(configured,monkeypatch,failure,reason):
    if failure=="digest":
        monkeypatch.setenv("SOILVISION_SOC_BASIC_SHA256","0"*64)
    elif failure=="missing":
        monkeypatch.setenv("SOILVISION_SOC_BASIC_PATH","/nonexistent")
    elif failure=="release":
        monkeypatch.setenv("SOILVISION_SOC_RELEASE_ID","soc-v1-experimental-1111111111111111")
    elif failure=="toggle":
        monkeypatch.setenv("SOILVISION_SOC_ENABLED","yes")
    else:
        configured.write_text(configured.read_text()+"\n")
    with TestClient(service_api.create_app(configured,PilotSettings("local"))) as c:
        assert c.get("/health").json()["status"]=="ok"
        assert c.get("/api/v1/models").json()["carbon_prediction"]=="unavailable"
        result=upload(c,"?carbon=true").json()
        assert len(result["lab"])==3
        assert result["carbon"]=={"status":"unavailable","reason":reason}


def test_pilot_auth_and_disabled(configured,monkeypatch):
    monkeypatch.setenv("SOILVISION_SOC_ENABLED","false")
    with TestClient(service_api.create_app(configured,PilotSettings("pilot",b"a"*64))) as c:
        assert c.get("/health").json()=={"status":"ok"}
        assert upload(c,"?carbon=true").status_code==403
        r=upload(c,"?carbon=true",headers={"X-SoilVision-Proxy-Key":"a"*64})
        assert r.json()["carbon"]=={"status":"disabled","reason":"operator_disabled"}
        assert r.headers["cache-control"]=="no-store"


def test_raw_quality_gate(configured):
    svc=CarbonService.from_env(hashlib.sha256(configured.read_bytes()).hexdigest())
    raw={"method_version":rt.METHOD_VERSION,"reference_sha256":svc.basic["reference_sha256"],
         "gray_calibration":"not_requested","lab":[80.,3.,5.],"warnings":["high_lightness_check_roi"]}
    assert svc.evaluate(raw,None)["status"]=="withheld"
    raw["gray_calibration"]="applied"
    assert svc.evaluate(raw,None)["reason"]=="incompatible_features"
