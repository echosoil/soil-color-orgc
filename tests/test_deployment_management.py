import importlib.util
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location("deploy",Path(__file__).resolve().parents[1]/"scripts/manage_soilvision_deployment.py")
d=importlib.util.module_from_spec(spec);spec.loader.exec_module(d)


def test_bind_guard():
    assert d.private_ip("10.0.100.43")=="10.0.100.43"
    assert d.private_ip("127.0.0.1")=="127.0.0.1"
    for ip in ("0.0.0.0","8.8.8.8","::","169.254.1.1"):
        with pytest.raises(ValueError):d.private_ip(ip)


def test_private_profile_no_overwrite(tmp_path):
    p=tmp_path/"profile.json"
    d.save(p,{"example":True})
    assert p.stat().st_mode & 0o777==0o600
    with pytest.raises(FileExistsError):d.save(p,{"example":False})


def test_promotion_preserves_pilot_network():
    ident="sha256:"+"a"*64
    pilot={"target":"pilot","reference_sha256":"ref","image_id":"old","variables":{"SOILVISION_BIND_IP":"10.0.100.43","SOILVISION_PROXY_KEY_PATH":"/pilot/key"}}
    staging={"target":"staging","soc_enabled":True,"reference_sha256":"ref","image_id":ident,
             "variables":{k:"release" for k in d.SOC_KEYS}}
    manifest={"image_id":ident,"nonroot_runtime_smoke_passed":True}
    checks=["locked candidate identity matches staging","authenticated expected model release","Python advisory audit",
            "restart and exact model release recovery","mixed SOC backend round concurrency 1","mixed SOC backend round concurrency 2"]
    evidence={"status":"LOCAL_CHECKS_PASSED_WITH_OPEN_GATES","checks":[{"check":k,"status":"PASS"} for k in checks],
              "containers":{"soil-colour":{"image_id":ident}},"release_manifest_sha256":"digest",
              "reference_sha256":"ref","carbon_release_id":"release"}
    out=d.promotion(pilot,staging,manifest,evidence,"digest")
    assert out["image_id"]==ident and out["soc_enabled"]
    assert out["variables"]["SOILVISION_PROXY_KEY_PATH"]=="/pilot/key"
    assert out["variables"]["SOILVISION_BIND_IP"]=="10.0.100.43"
    with pytest.raises(ValueError):d.promotion(pilot,staging,manifest,evidence,"wrong")
    evidence["checks"].append({"check":"bad","status":"FAIL"})
    with pytest.raises(ValueError):d.promotion(pilot,staging,manifest,evidence,"digest")


def test_env_ignores_stale_exports(monkeypatch):
    monkeypatch.setenv("SOILVISION_SOC_RELEASE_ID","stale")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME","wrong")
    env=d.compose_env({"variables":{"SOIL_COLOUR_REFERENCE":"/reference"}},"tag")
    assert env["SOILVISION_IMAGE"]=="tag"
    assert "SOILVISION_SOC_RELEASE_ID" not in env and "COMPOSE_PROJECT_NAME" not in env
