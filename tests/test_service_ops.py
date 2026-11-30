from fastapi.testclient import TestClient
import pytest
from soil_color_orgc.service_api import create_app
from soil_color_orgc.service_ops import PilotSettings, OpsCounters

KEY=b"a"*64


@pytest.fixture
def client(tmp_path):
    ref=tmp_path/"reference.csv"
    ref.write_text("h,V,C,X_D65,Y_D65,Z_D65\n10YR,3,4,0.15,0.14,0.07\n")
    with TestClient(create_app(ref, PilotSettings("pilot", KEY))) as c:
        yield c


def test_pilot_guard(client):
    assert client.get("/health").json()=={"status":"ok"}
    for path in ("/","/docs","/openapi.json","/ops/metrics","/api/v1/models","/assets/soilvision.js"):
        assert client.get(path).status_code==403
        r=client.get(path,headers={"X-SoilVision-Proxy-Key":KEY.decode()})
        assert r.status_code==200
        assert r.headers["cache-control"]=="no-store"
    for path in ("analyze","preview","gray-preview"):
        assert client.post("/api/v1/"+path,content=b"bad").status_code==403
    assert client.get("/",headers={"X-SoilVision-Proxy-Key":"bad"}).status_code==403


def test_metrics_bounded_and_private(client):
    headers={"X-SoilVision-Proxy-Key":KEY.decode()}
    client.get("/private-name?sample=secret",headers=headers)
    client.get("/health?sample=secret")
    result=client.get("/ops/metrics",headers=headers)
    assert result.status_code==200
    assert "secret" not in result.text and "private-name" not in result.text and KEY.decode() not in result.text
    assert any(r["route"]=="other" and r["status"]=="404" for r in result.json()["requests"])


def test_configuration_fails_closed(tmp_path,monkeypatch):
    monkeypatch.setenv("SOILVISION_MODE","pilot")
    monkeypatch.delenv("SOILVISION_PROXY_KEY_FILE",raising=False)
    with pytest.raises(RuntimeError):
        PilotSettings.from_env()
    path=tmp_path/"key"
    path.write_text("bad")
    monkeypatch.setenv("SOILVISION_PROXY_KEY_FILE",str(path))
    with pytest.raises(RuntimeError):
        PilotSettings.from_env()
    path.write_bytes(KEY+b"\n")
    assert PilotSettings.from_env().proxy_key==KEY
