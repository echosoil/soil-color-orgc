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


def test_prometheus_histogram_and_privacy(client):
    headers={"X-SoilVision-Proxy-Key":KEY.decode()}
    ops=client.app.state.ops
    ops.record("/api/v1/analyze",200,.02)
    ops.record("/api/v1/analyze",200,.08)
    ops.record("/untrusted-private",503,.01)
    ops.record_carbon({"status":"withheld","reason":"raw_image_quality_review","sample":"secret"})
    ops.record_quality({"status":"review","sample":"secret"})
    ops.upload_started()
    ops.upload_rejected()
    assert client.get("/ops/metrics?format=prometheus").status_code==403
    r=client.get("/ops/metrics?format=prometheus",headers=headers)
    assert r.status_code==200 and "version=0.0.4" in r.headers["content-type"]
    assert 'soilvision_http_request_duration_seconds_bucket{route="/api/v1/analyze",status="200",le="0.025"} 1' in r.text
    assert 'soilvision_http_request_duration_seconds_bucket{route="/api/v1/analyze",status="200",le="+Inf"} 2' in r.text
    assert 'soilvision_uploads_active 1' in r.text
    assert 'soilvision_upload_busy_total 1' in r.text
    assert 'soilvision_colour_results_total{status="review"} 1' in r.text
    assert 'soilvision_carbon_results_total{status="withheld",mode="none",reason="raw_image_quality_review"} 1' in r.text
    assert "secret" not in r.text and "untrusted-private" not in r.text and KEY.decode() not in r.text
    assert 'route="/ops/metrics"' not in r.text
    ops.upload_finished()
    assert client.get("/ops/metrics",headers=headers).json()["active_uploads"]==0


def test_upload_slot_counter_released_on_bad_body(client):
    headers={"X-SoilVision-Proxy-Key":KEY.decode(),"Content-Type":"image/png"}
    assert client.post("/api/v1/analyze",headers=headers,content=b"bad").status_code==422
    assert client.app.state.ops.active_uploads==0
    slots=client.app.state.admission
    assert client.portal.call(slots.acquire) is None
    assert client.portal.call(slots.acquire) is None
    try:
        assert client.post("/api/v1/analyze",headers=headers,content=b"bad").status_code==503
        assert client.app.state.ops.busy_rejections==1
    finally:
        client.portal.call(slots.release)
        client.portal.call(slots.release)
