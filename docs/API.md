# SoilVision API v1

The service uses FastAPI (application version 0.5.0) with a static browser interface. Routes are relative to the configured base URL; examples use an isolated loopback colour-only preview. Restricted deployments require authorized HTTPS access via the trusted proxy. Use /openapi.json for the running contract, not historical phase examples.

| Method and route | Purpose |
| --- | --- |
| GET / | Browser interface |
| GET /health | Colour service readiness; pilot may minimize exposed metadata |
| GET /api/v1/models | Method, reference digest, carbon availability and limits |
| POST /api/v1/preview | Oriented, uncorrected PNG preview |
| POST /api/v1/gray-preview | Grey region diagnostics; optional gray_roi |
| POST /api/v1/analyze | Colour and optional SOC/SOM JSON result |
| GET /docs, /openapi.json | Interactive API / schema, subject to access policy |
| GET /ops/metrics | Private operator JSON or ?format=prometheus; not a public endpoint |

Uploads are raw bytes, not multipart. Content-Type must match JPEG, PNG or WebP. The 8 MiB upload cap, 20 MP decoded image cap and dimension limits are exposed in model metadata. ROI coordinates are normalized x0,y0,x1,y1 after EXIF and portrait orientation. The analysis pixel rectangle describes the processed image. gray_roi requires gray=true on analyze.

~~~bash
BASE=http://127.0.0.1:8086
curl -fsS "$BASE/health"
curl -fsS "$BASE/api/v1/models"
curl -fsS -H 'Content-Type: image/jpeg' --data-binary @authorized-soil.jpg \
  "$BASE/api/v1/analyze?gray=false" -o analysis.json
curl -fsS -H 'Content-Type: image/jpeg' --data-binary @authorized-soil.jpg \
  "$BASE/api/v1/preview" -o preview.png
~~~

For an authorized, explicitly enabled SOC deployment:

~~~bash
curl -fsS -H 'Content-Type: image/jpeg' --data-binary @authorized-soil.jpg \
  "$BASE/api/v1/analyze?carbon=true&texture=sandy" -o analysis-soc.json
~~~

Adapt BASE and authentication to the approved HTTPS staging/pilot endpoint; do not disable certificate checks or place credentials in URLs. Use carbon=true only where model metadata confirms the intended experimental release. Without opt-in, the API does not run carbon inference. The browser may initially select carbon when the model is available and allows opt-out.

Colour output reports quality, Lab, Munsell matching and warnings. Carbon status may be experimental, withheld, unavailable or disabled. Experimental output includes model mode/release, SOC and derived SOM in dry-soil mass %, nominal 90% and research 95% intervals, applicability and warnings. Unsupported/missing texture falls back to image-only; raw uncorrected Lab drives SOC even when grey correction changes displayed colour. Null or withheld means unavailable, not zero. See [scientific scope](SCIENTIFIC_SCOPE.md).

Expected error classes include 400 malformed/empty input, 408 upload timeout, 413 limits, 415 unsupported media, 422 invalid ROI/image and 503 analysis_busy with Retry-After 2 for admission exhaustion. An edge proxy may return 401/403/429 or its own rejection. Do not blindly retry errors or treat every HTTP 200 result as scientifically valid. Two active uploads, eight waiters and three-second admission wait are bounded settings, not an SLA. See [admission](service-phase5g-admission.md).

No persistent uploaded-image storage is implemented in the app; proxy buffering/logs, infrastructure and client downloads are separate privacy responsibilities. Keep analysis outputs local unless authorized.
