# Phase 4D.3 — complete experimental SoilVision UI

The browser reads /api/v1/models on startup. If the frozen release is available, carbon estimation is initially selected (explicit opt-out); texture is optional and categories come from the API, with known unsupported choices labelled as image-only fallback. Disabled, unavailable and metadata failure states leave colour analysis usable. Reload the page after operator configuration changes. A request returns raw-Lab SOC even if the displayed colour uses grey correction. Raw image review may withhold carbon, independently of colour status.

Results show SOC and derived SOM in dry-soil mass %, nominal 90% interval, interval graphic, model selection, applicability, limitations and a collapsed 95% research interval/model provenance. Null values or impossible SOM bounds display as unavailable, never zero. Changing texture/opt-in/ROI/grey settings invalidates the previous result. JSON download preserves the response; CSV includes the nested carbon object plus flat numeric fields and model metadata. No extra dependencies, external scripts, training, public model access or API contract change.

## Test staging (not the existing pilot)

Reuse exact private frozen artifact paths and hashes from Phase 4D.2; keep UID 10001 read access, authorized matching Munsell reference and local TLS state. Rebuild the image at the reviewed revision; the frontend is copied into the image, so a browser reload alone is insufficient.

    export SOILVISION_IMAGE="soilvision:staging-$(git rev-parse --short=12 HEAD)"
    docker build -f Dockerfile.service -t "$SOILVISION_IMAGE" .
    docker compose -p soilvision-staging -f docker-compose.staging.yml -f docker-compose.soc.yml up -d --wait

Forward remote port 8443 in VS Code and open https://localhost:8443/ (verify staging CA as documented in service-phase5b-staging.md). Use staging credentials. Confirm availability, upload an authorized photo, basic and supported texture inference, other fallback for the reviewed release, raw invariance with grey correction, opt-out, invalidation of old results, downloads and responsive layout/keyboard operation. Use only the authorized staging origin and do not share credentials or private image/results.

Automated acceptance (existing ops environment with httpx and Playwright Chromium installed):

    EVIDENCE="outputs/staging-evidence/soc-ui-$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/validate_soilvision_staging.py --out "$EVIDENCE" --browser --restart --soc-release "$SOILVISION_SOC_RELEASE_ID"

This adds SOC-enabled browser checks using synthetic images to existing staging suite. The SOC browser test assumes sandy supported and other below minimum for the reviewed release; a different release requires review. It checks the full JSON and flat CSV fields, texture fallback, raw-vs-grey equality and opt-out; recovery checks expected release after restart. Benchmark still measures colour-only direct backend, not SOC capacity. Existing default suite remains colour-only and expects disabled metadata; to test disabled mode recreate staging without the SOC overlay, run default suite, then restore approved overlay. Evidence is aggregate; no upload bodies, credentials or per-sample predictions. Advisory scan optional; no public security/capacity or EOSC acceptance claim.
