"""Fail-closed restricted-pilot gate and bounded process-local telemetry."""
from dataclasses import dataclass
import math
import hmac
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic

from starlette.responses import JSONResponse

PROXY_HEADER = b"x-soilvision-proxy-key"
ROUTES = {"/", "/health", "/api/v1/models", "/api/v1/analyze",
          "/api/v1/preview", "/api/v1/gray-preview", "/ops/metrics",
          "/docs", "/redoc", "/openapi.json", "/assets/soilvision.css",
          "/assets/soilvision.js"}


@dataclass(frozen=True)
class PilotSettings:
    mode: str
    proxy_key: bytes = b""

    @classmethod
    def from_env(cls):
        mode = os.getenv("SOILVISION_MODE", "local")
        if mode == "local":
            return cls(mode)
        if mode != "pilot":
            raise RuntimeError("SOILVISION_MODE must be local or pilot")
        path = os.getenv("SOILVISION_PROXY_KEY_FILE")
        if not path:
            raise RuntimeError("Pilot requires SOILVISION_PROXY_KEY_FILE")
        with Path(path).open("rb") as handle:
            raw = handle.read(256).strip()
        if not re.fullmatch(rb"[0-9a-f]{64}", raw):
            raise RuntimeError("Proxy key must be 64 lowercase hex characters")
        return cls(mode, raw)


LATENCY_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1., 2.5, 5., 10., 30.)
UPLOAD_ROUTES = {"/api/v1/analyze", "/api/v1/preview", "/api/v1/gray-preview"}
CARBON_STATES = ("disabled", "unavailable", "experimental")
QUALITY_STATES = ("ok", "review", "insufficient_soil_pixels", "other")


class OpsCounters:
    """Fixed route/status buckets, no identifiers, bodies, query strings or IPs."""
    def __init__(self):
        self.lock = Lock()
        self.started = monotonic()
        self.counts = {}
        self.carbon_counts = {}
        self.latency = {}
        self.quality_counts = {}
        self.active_uploads = 0
        self.busy_rejections = 0
        self.queue_depth = 0
        self.queue_peak = 0
        self.queue_outcomes = {k: 0 for k in ('admitted','timeout','cancelled')}
        self.queue_rejections = {k: 0 for k in ('queue_full','queue_timeout')}
        self.queue_wait_sum = 0.
        self.queue_wait_buckets = [0] * len(LATENCY_BUCKETS)

    def record(self, route, status, duration):
        if route == "/ops/metrics":
            return  # Scrapes must not alter request metrics.
        route = route if route in ROUTES else "other"
        duration = max(0., duration) if math.isfinite(duration) else 0.
        status = str(status) if 100 <= status <= 599 else "other"
        key = (route, status)
        with self.lock:
            row = self.counts.setdefault(key, {"requests": 0, "total_seconds": 0., "max_seconds": 0.})
            row["requests"] += 1
            row["total_seconds"] += duration
            row["max_seconds"] = max(row["max_seconds"], duration)
            buckets = self.latency.setdefault(key, [0] * len(LATENCY_BUCKETS))
            for i, bound in enumerate(LATENCY_BUCKETS):
                if duration <= bound:
                    buckets[i] += 1

    def upload_started(self):
        with self.lock:
            self.active_uploads += 1

    def upload_finished(self):
        with self.lock:
            self.active_uploads -= 1

    def upload_rejected(self, reason="queue_full"):
        with self.lock:
            self.busy_rejections += 1
            if reason in self.queue_rejections:
                self.queue_rejections[reason] += 1

    def queue_entered(self):
        with self.lock:
            self.queue_depth += 1
            self.queue_peak = max(self.queue_peak, self.queue_depth)

    def queue_left(self, outcome, duration):
        with self.lock:
            self.queue_depth -= 1
            self.queue_outcomes[outcome] += 1
            self.queue_wait_sum += duration
            for i, bound in enumerate(LATENCY_BUCKETS):
                if duration <= bound:
                    self.queue_wait_buckets[i] += 1

    def record_quality(self, result):
        status = result.get("status")
        if status not in QUALITY_STATES:
            status = "other"
        with self.lock:
            self.quality_counts[status] = self.quality_counts.get(status, 0) + 1

    def record_carbon(self, result):
        status = result.get("status")
        status = status if status in {"experimental", "disabled", "unavailable", "withheld"} else "other"
        mode = result.get("mode")
        mode = mode if mode in {"basic", "enhanced"} else "none"
        reason = result.get("fallback_reason") or result.get("reason") or "none"
        if reason not in {"none", "texture_not_provided", "texture_unseen", "texture_low_support",
                          "texture_domain_unavailable", "operator_disabled", "invalid_configuration",
                          "artifact_verification_failed", "artifact_incompatible", "incompatible_features",
                          "raw_image_quality_review", "prediction_failed"}:
            reason = "other"
        with self.lock:
            key = (status, mode, reason)
            self.carbon_counts[key] = self.carbon_counts.get(key, 0) + 1

    def snapshot(self):
        with self.lock:
            return {"uptime_seconds": round(monotonic()-self.started, 3),
                    "scope": "single_process_since_start",
                    "active_uploads": self.active_uploads,
                    "busy_rejections": self.busy_rejections,
                    "queue": {"depth": self.queue_depth, "peak": self.queue_peak,
                              "outcomes": dict(self.queue_outcomes),
                              "rejections": dict(self.queue_rejections),
                              "wait_total_seconds": self.queue_wait_sum},
                    "quality": dict(self.quality_counts),
                    "carbon": [{"status": k[0], "mode": k[1], "reason": k[2], "requests": v}
                               for k,v in sorted(self.carbon_counts.items())],
                    "requests": [{"route": k[0], "status": k[1], **dict(v)}
                                 for k,v in sorted(self.counts.items())]}

    def prometheus(self, carbon_status, max_active, max_waiting=0, queue_timeout=0):
        # One consistent snapshot; fixed labels only, no user values or hashes.
        with self.lock:
            lines = []
            def family(name, kind, help_text):
                lines.extend((f"# HELP {name} {help_text}", f"# TYPE {name} {kind}"))
            def sample(name, value, labels=""):
                lines.append(f"{name}{labels} {value}")
            family("soilvision_process_uptime_seconds", "gauge", "Seconds since application startup.")
            sample("soilvision_process_uptime_seconds", max(0., monotonic()-self.started))
            family("soilvision_model_state", "gauge", "One-hot frozen carbon model availability.")
            for state in CARBON_STATES:
                sample("soilvision_model_state", int(carbon_status==state), '{state="'+state+'"}')
            family("soilvision_uploads_active", "gauge", "Admitted uploads including body read and processing.")
            sample("soilvision_uploads_active", self.active_uploads)
            family("soilvision_upload_slots", "gauge", "Configured simultaneous upload limit.")
            sample("soilvision_upload_slots", max_active)
            family("soilvision_upload_busy_total", "counter", "Uploads rejected by application admission limit.")
            sample("soilvision_upload_busy_total", self.busy_rejections)
            for name,value,desc in (
                ("soilvision_queue_depth",self.queue_depth,"Current waiting uploads."),
                ("soilvision_queue_peak",self.queue_peak,"Maximum observed waiting uploads since start."),
                ("soilvision_queue_capacity",max_waiting,"Maximum waiting uploads."),
                ("soilvision_queue_timeout_seconds",queue_timeout,"Maximum admission wait in seconds."),
            ):
                family(name,"gauge",desc)
                sample(name,value)
            family("soilvision_queue_outcomes_total","counter","Completed queue waits by outcome.")
            for outcome,count in self.queue_outcomes.items():
                sample("soilvision_queue_outcomes_total",count,'{outcome="'+outcome+'"}')
            family("soilvision_queue_rejections_total","counter","Application admission rejections by reason.")
            for reason,count in self.queue_rejections.items():
                sample("soilvision_queue_rejections_total",count,'{reason="'+reason+'"}')
            family("soilvision_queue_wait_seconds","histogram","Completed queue waits including timeout and cancellation.")
            for bound,count in zip(LATENCY_BUCKETS,self.queue_wait_buckets):
                sample("soilvision_queue_wait_seconds_bucket",count,'{le="'+str(bound)+'"}')
            total=sum(self.queue_outcomes.values())
            sample("soilvision_queue_wait_seconds_bucket",total,'{le="+Inf"}')
            sample("soilvision_queue_wait_seconds_count",total)
            sample("soilvision_queue_wait_seconds_sum",self.queue_wait_sum)
            family("soilvision_http_requests_total", "counter", "Completed application HTTP requests excluding metrics scrapes.")
            for (route,status), row in sorted(self.counts.items()):
                sample("soilvision_http_requests_total", row["requests"], '{route="'+route+'",status="'+status+'"}')
            family("soilvision_http_request_duration_seconds", "histogram", "Application request duration including body read and response generation.")
            for (route,status), row in sorted(self.counts.items()):
                labels='route="'+route+'",status="'+status+'"'
                for bound,count in zip(LATENCY_BUCKETS,self.latency[(route,status)]):
                    sample("soilvision_http_request_duration_seconds_bucket",count,'{'+labels+',le="'+str(bound)+'"}')
                sample("soilvision_http_request_duration_seconds_bucket",row["requests"],'{'+labels+',le="+Inf"}')
                sample("soilvision_http_request_duration_seconds_count",row["requests"],'{'+labels+'}')
                sample("soilvision_http_request_duration_seconds_sum",row["total_seconds"],'{'+labels+'}')
            family("soilvision_colour_results_total", "counter", "Colour analysis results by quality outcome.")
            for status in QUALITY_STATES:
                sample("soilvision_colour_results_total",self.quality_counts.get(status,0),'{status="'+status+'"}')
            family("soilvision_carbon_results_total", "counter", "Carbon evaluation outcomes by bounded model state and reason.")
            for (status,mode,reason), count in sorted(self.carbon_counts.items()):
                sample("soilvision_carbon_results_total",count,'{status="'+status+'",mode="'+mode+'",reason="'+reason+'"}')
            return "\n".join(lines)+"\n"


class OperationsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        state = scope["app"].state
        started = monotonic()
        path = scope["path"]
        status = 500
        response_started = False

        async def capture(message):
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = [(k,v) for k,v in message.get("headers", [])
                           if k.lower() not in {b"cache-control", b"x-content-type-options",
                                                b"referrer-policy", b"x-frame-options",
                                                b"permissions-policy"}]
                headers += [(b"cache-control", b"no-store"),
                            (b"x-content-type-options", b"nosniff"),
                            (b"referrer-policy", b"no-referrer"),
                            (b"x-frame-options", b"DENY"),
                            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()")]
                message = dict(message, headers=headers)
            await send(message)

        try:
            if state.pilot.mode == "pilot":
                # Only the tiny readiness response is available without proxy proof.
                # Docker health check uses it; restrict the backend at network level.
                values = [v for k,v in scope["headers"] if k.lower() == PROXY_HEADER]
                if path == "/health" and scope["method"] == "GET" and not values:
                    response = JSONResponse({"status": "ok"})
                    return await response(scope, receive, capture)
                if len(values) != 1 or not hmac.compare_digest(values[0], state.pilot.proxy_key):
                    response = JSONResponse({"detail": "trusted_proxy_required"}, status_code=403)
                    return await response(scope, receive, capture)
            return await self.app(scope, receive, capture)
        except Exception:
            # Avoid reflecting exception details or input metadata in response/logs.
            # If streaming already began, do not send a second start.
            if not response_started:
                response = JSONResponse({"detail": "internal_service_error"}, status_code=500)
                return await response(scope, receive, capture)
            raise
        finally:
            state.ops.record(path, status, monotonic()-started)
