"""Local-preview HTTP interface for soil-colour analysis."""
import asyncio
from contextlib import asynccontextmanager
import math
import os
from pathlib import Path

import cv2
from fastapi import FastAPI, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse, JSONResponse, Response

from .service_preview import preview_payload, colour_swatches, gray_preview_payload

from .echorepo_view import colour_view
from .analysis import Reference, analyze_image
from .service_ops import PilotSettings, OperationsMiddleware, OpsCounters
from .service_carbon import CarbonService
from .service_admission import Admission
from .service_image import (
    MEDIA_FORMATS, MAX_BYTES, MAX_DIMENSION, MAX_PIXELS, ImageRejected, decode_image,
)

MAX_ACTIVE_REQUESTS = 2
MAX_WAITING_REQUESTS = 8
QUEUE_TIMEOUT_SECONDS = 3.
BODY_TIMEOUT_SECONDS = 15


def parse_roi(raw):
    if raw is None:
        return None
    try:
        points = tuple(float(v) for v in raw.split(","))
        if len(points) != 4 or not all(math.isfinite(v) for v in points):
            raise ValueError
        x0, y0, x1, y1 = points
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError
        return points
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "invalid_roi") from exc


async def read_bounded_body(request):
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            length = int(declared)
        except ValueError as exc:
            raise HTTPException(400, "invalid_content_length") from exc
        if length < 0:
            raise HTTPException(400, "invalid_content_length")
        if length > MAX_BYTES:
            raise HTTPException(413, "image_too_large")
    body = bytearray()
    try:
        async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "image_too_large")
                body.extend(chunk)
    except TimeoutError as exc:
        raise HTTPException(408, "image_upload_timeout") from exc
    except ClientDisconnect as exc:
        raise HTTPException(400, "image_upload_disconnected") from exc
    if not body:
        raise HTTPException(400, "empty_image")
    return bytes(body)


def analyze_payload(body, media, reference, roi, gray, gray_roi=None, carbon_service=None,
                    texture=None, ops=None, echorepo=False):
    image, decoding = decode_image(body, media)
    # Carbon uses the raw extraction even when corrected colour is requested.
    raw = None
    if carbon_service is not None and carbon_service.status == "experimental" and gray:
        raw = analyze_image(image, reference, roi=roi, gray=False)
    result = analyze_image(image, reference, roi=roi, gray=gray, gray_roi=gray_roi)
    result["swatches"] = colour_swatches(result, reference)
    result["image_decoding"] = decoding
    result["scientific_status"] = "exploratory_colour_characterization_not_lab_measurement"
    if ops is not None:
        ops.record_quality(result)
    if carbon_service is not None:
        carbon = carbon_service.evaluate(raw if raw is not None else result, texture)
        result["carbon"] = carbon
        if ops is not None:
            ops.record_carbon(carbon)
    if echorepo:
        return colour_view(result, reference.sha256)
    return result


def create_app(reference_path=None, pilot_settings=None):
    @asynccontextmanager
    async def lifespan(app):
        configured = reference_path or os.environ.get("SOIL_COLOUR_REFERENCE")
        if not configured:
            raise RuntimeError("Set SOIL_COLOUR_REFERENCE to an approved local reference CSV")
        app.state.reference = Reference.from_csv(Path(configured))
        app.state.pilot = pilot_settings if pilot_settings is not None else PilotSettings.from_env()
        app.state.ops = OpsCounters()
        app.state.admission = Admission(MAX_ACTIVE_REQUESTS, MAX_WAITING_REQUESTS,
                                        QUEUE_TIMEOUT_SECONDS, app.state.ops)
        app.state.carbon = CarbonService.from_env(app.state.reference.sha256)
        cv2.setNumThreads(1)
        yield

    app = FastAPI(
        title="ECHO Soil Colour Analysis",
        version="0.5.0",
        description=(
            "Exploratory soil colour characterization. "
            "Optional experimental SOC/SOM prediction, not laboratory measurement. "
            "Restricted pilot requires an authorized proxy."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(OperationsMiddleware)
    web_dir = Path(__file__).with_name("web")
    page_headers = {
        "Content-Security-Policy": (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "img-src 'self' blob:; connect-src 'self'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'none'"
        ),
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(web_dir / "index.html", headers=page_headers)

    @app.get("/assets/soilvision.css", include_in_schema=False)
    def stylesheet():
        return FileResponse(web_dir / "soilvision.css", media_type="text/css",
                            headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/assets/soilvision.js", include_in_schema=False)
    def javascript():
        return FileResponse(web_dir / "soilvision.js", media_type="text/javascript",
                            headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/health")
    def health(request: Request):
        return {"status": "ok", "reference_sha256": request.app.state.reference.sha256,
                "carbon_prediction": request.app.state.carbon.status}

    @app.get("/ops/metrics", include_in_schema=False)
    def ops_metrics(request: Request, format: str = Query("json", max_length=16)):
        state = request.app.state
        if format == "prometheus":
            return Response(state.ops.prometheus(state.carbon.status, MAX_ACTIVE_REQUESTS,
                                                           state.admission.max_waiting, state.admission.timeout),
                            media_type="text/plain; version=0.0.4; charset=utf-8")
        if format != "json":
            raise HTTPException(422, "invalid_metrics_format")
        return state.ops.snapshot()

    @app.get("/api/v1/models")
    def models(request: Request):
        return {
            "method": "soil-colour-v2-preview",
            "reference_sha256": request.app.state.reference.sha256,
            **request.app.state.carbon.metadata(),
            "planned_carbon_quantity": "SOC",
            "service_mode": request.app.state.pilot.mode,
            "limits": {
                "max_upload_bytes": MAX_BYTES, "max_pixels": MAX_PIXELS,
                "max_dimension": MAX_DIMENSION, "media_types": list(MEDIA_FORMATS),
                "max_active_requests": MAX_ACTIVE_REQUESTS,
                "max_waiting_requests": request.app.state.admission.max_waiting,
                "queue_timeout_seconds": request.app.state.admission.timeout,
            },
        }

    @app.post(
        "/api/v1/analyze",
        responses={
            400: {"description": "Empty or malformed upload"},
            408: {"description": "Upload timed out"},
            413: {"description": "Upload or image dimensions exceed limits"},
            415: {"description": "Unsupported media type or encoding"},
            422: {"description": "Invalid image or ROI"},
            503: {"description": "Analysis capacity exhausted"},
        },
        openapi_extra={"requestBody": {"required": True, "content": {
            m: {"schema": {"type": "string", "format": "binary"}} for m in MEDIA_FORMATS
        }}},
    )
    async def analyze(
        request: Request,
        echorepo: bool = Query(False, description="Compact ECHOREPO colour response, incompatible with carbon"),
        carbon: bool = Query(False, description="Opt in to experimental SOC/SOM prediction from raw Lab"),
        texture: str | None = Query(None, max_length=64, description="Optional soil texture; unsupported categories fall back to image-only"),
        gray: bool = Query(False, description="Request eleven-patch grey correction"),
        gray_roi: str | None = Query(None, max_length=128, description="Exact manual grey strip, normalized x0,y0,x1,y1"),
        roi: str | None = Query(None, max_length=128, description=(
            "x0,y0,x1,y1 normalized coordinates after EXIF and portrait orientation"
        )),
    ):
        if echorepo and (carbon or texture is not None):
            raise HTTPException(422, "echorepo_colour_only")
        region = parse_roi(roi)
        manual = parse_roi(gray_roi)
        if manual is not None and not gray:
            raise HTTPException(422, "gray_roi_requires_gray_true")
        return await process_upload(
            request, analyze_payload, request.app.state.reference, region, gray, manual,
            request.app.state.carbon if carbon else None, texture, request.app.state.ops, echorepo
        )

    @app.post(
        "/api/v1/preview",
        response_class=Response,
        responses={200: {"content": {"image/png": {}}, "description": "Oriented uncorrected preview"}},
        openapi_extra={"requestBody": {"required": True, "content": {
            m: {"schema": {"type": "string", "format": "binary"}} for m in MEDIA_FORMATS
        }}},
    )
    async def preview(request: Request):
        return await process_upload(request, preview_payload)

    @app.post("/api/v1/gray-preview", openapi_extra={"requestBody": {"required": True, "content": {
        m: {"schema": {"type": "string", "format": "binary"}} for m in MEDIA_FORMATS
    }}})
    async def gray_preview(request: Request, gray_roi: str | None = Query(None, max_length=128)):
        return await process_upload(request, gray_preview_payload, parse_roi(gray_roi))

    return app


async def process_upload(request, processor, *args):
    media = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media not in MEDIA_FORMATS:
        raise HTTPException(415, "unsupported_media_type")
    if request.headers.get("content-encoding", "identity").strip().lower() != "identity":
        raise HTTPException(415, "unsupported_content_encoding")
    # Reject known oversize/malformed lengths before taking a slot or queueing.
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            length = int(declared)
        except ValueError as exc:
            raise HTTPException(400, "invalid_content_length") from exc
        if length < 0:
            raise HTTPException(400, "invalid_content_length")
        if length > MAX_BYTES:
            raise HTTPException(413, "image_too_large")
    gate = request.app.state.admission
    reason = await gate.acquire()
    if reason is not None:
        # Keep the existing API error contract; reason is internal telemetry.
        raise HTTPException(503, "analysis_busy", headers={"Retry-After": "2"})
    deferred_release = False
    try:
        body = await read_bounded_body(request)
        try:
            # Do not release capacity on a cancelled HTTP task while its
            # native worker continues. Shield the worker, then hand ownership
            # of the slot to its completion callback if the caller cancels.
            worker = asyncio.create_task(run_in_threadpool(processor, body, media, *args))
            try:
                result = await asyncio.shield(worker)
            except asyncio.CancelledError:
                deferred_release = True
                def release_after_worker(task):
                    try:
                        if not task.cancelled():
                            task.exception()
                    finally:
                        gate.release()
                worker.add_done_callback(release_after_worker)
                raise
        except ImageRejected as exc:
            status = 413 if str(exc) in {"image_dimensions_exceeded", "icc_profile_too_large"} else 422
            raise HTTPException(status, str(exc)) from exc
        except (ValueError, cv2.error) as exc:
            raise HTTPException(422, "image_analysis_failed") from exc
        if isinstance(result, bytes):
            return Response(result, media_type="image/png", headers={
                "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            })
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    finally:
        if not deferred_release:
            gate.release()


app = create_app()
