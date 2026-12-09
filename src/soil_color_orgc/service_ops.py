"""Fail-closed restricted-pilot gate and bounded process-local telemetry."""
from dataclasses import dataclass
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


class OpsCounters:
    """Fixed route/status buckets, no identifiers, bodies, query strings or IPs."""
    def __init__(self):
        self.lock = Lock()
        self.started = monotonic()
        self.counts = {}
        self.carbon_counts = {}

    def record(self, route, status, duration):
        route = route if route in ROUTES else "other"
        status = str(status) if 100 <= status <= 599 else "other"
        key = (route, status)
        with self.lock:
            row = self.counts.setdefault(key, {"requests": 0, "total_seconds": 0., "max_seconds": 0.})
            row["requests"] += 1
            row["total_seconds"] += duration
            row["max_seconds"] = max(row["max_seconds"], duration)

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
                    "carbon": [{"status": k[0], "mode": k[1], "reason": k[2], "requests": v}
                               for k,v in sorted(self.carbon_counts.items())],
                    "requests": [{"route": k[0], "status": k[1], **dict(v)}
                                 for k,v in sorted(self.counts.items())]}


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
