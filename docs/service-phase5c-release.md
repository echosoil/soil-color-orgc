# Phase 5C — controlled pilot promotion and locked release candidate

PR #21's CI passed. Operator staging report ffb4195d41d2d024e1ff5de7ea20a8006aca46df had working API/metadata, TLS/auth, rate limit, colour benchmark and restart; both local Chromium checks failed with TargetClosedError, audit not run. Do not mark the suite passed. The browser error is inconclusive, not proof of a UI defect or proof of a working browser. Run scripts/check_soilvision_browser.py in the same ops environment; if runtime fails, install matching Chromium (python -m playwright install chromium) and ask administrator to install missing libraries if indicated. Re-run the staging suite with --browser --restart --soc-release and review aggregate evidence. Do not disable sandbox or TLS for public use.

## Interim upgrade to existing authenticated pilot

This is an operator-approved restricted research pilot upgrade, NOT unrestricted public production or EOSC acceptance. Require reference and model use rights, existing trusted HTTPS proxy, firewall/encrypted backend connection, approved access policy, manual browser smoke on staging (basic/enhanced/other/opt-out, downloads, no JS errors), and review outstanding scan risk before promotion. Preserve existing pilot configuration, including bind address, proxy key path, reference mount, published port and credentials. Do not recreate the proxy or expose backend publicly.

Use exact already tested local image (do not rebuild from tag), verify its ID:
    docker image inspect soilvision:staging-ffb4195d41d2 --format '{{.Id}}'
Expected sha256:43b7517998162d8e969175088b60a331c53bf76d217a757703717ad82cded846.
Use existing private SOC paths/hashes from PR #20; recheck hashes and UID read access. Inspect running pilot with docker compose -p soilvision-pilot -f docker-compose.pilot.yml ps (using existing env). Capture previous image ID from docker inspect --format '{{.Image}}' CONTAINER_ID. Assign a unique local rollback tag to that ID, and preserve previous compose/config privately. Verify the proposed Compose config locally (do not share paths or credentials). Set SOILVISION_IMAGE to a unique tag of the tested image, keep existing port 8086 and bind address, use:

    docker compose -p soilvision-pilot -f docker-compose.pilot.yml -f docker-compose.soc.yml up -d --wait --no-build

No down required. After upgrade, check authenticated HTTPS /api/v1/models reports exact release and reference SHA, anonymous access 401, /ops/metrics hidden, basic/enhanced/other smoke and opt-out in browser. If a check fails restore previous image tag and previous compose flags (omit SOC overlay if it was absent); run up -d --wait --no-build and recheck colour service. No retraining. No load or malformed-image stress tests against live pilot without separate approval.

## Locked release candidate

This is separate from interim promotion. Build from the reviewed checkout with a Python base pinned by registry digest and wheel hashes. The earlier image was built using floating requirements and base tag; do not claim bit-for-bit reproducibility. Exact dependency versions come from tested image inventory; wheels are retrieved afresh from PyPI, not proven byte-identical to earlier installed packages. The wheelhouse is platform-specific and only binary wheels are accepted. Retain the context and manifest securely; no private data/model paths copied. Docker build uses local base and offline hash-verified installation. Base update, wheel changes and code changes require new acceptance evidence. An approved base digest is an operator decision, not inferred from the old image.

    docker pull python:3.12-slim
    docker image inspect python:3.12-slim --format '{{json .RepoDigests}}'
    # Review/approve digest and set exact reference, e.g. python@sha256:... from inspection.
    BASE_IMAGE="python@sha256:REPLACE_WITH_APPROVED_DIGEST"
    TESTED_IMAGE="sha256:43b7517998162d8e969175088b60a331c53bf76d217a757703717ad82cded846"
    RELEASE="outputs/releases/$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/build_soilvision_release.py --tested-image "$TESTED_IMAGE" \
      --base-image "$BASE_IMAGE" --ack-candidate-not-approved yes --out "$RELEASE"

The builder uses a clean tracked Git checkout, checks platform and Python 3.12 compatibility, exact pins, wheel metadata and digests, builds a minimal context without network for RUN instructions, checks pip freeze and pip check, emits release-manifest.json. It requires Docker access, PyPI access for wheel acquisition and a local approved base digest. If versions are unavailable for the platform or base incompatible, stop; do not silently loosen versions. Python patch version changes are recorded. The image tag includes commit and lock prefix, but always retain/verify exact image ID before promotion.

Recreate localhost staging with the candidate image tag and the existing SOC overlay. Repeat enabled and disabled browser tests, dependency audit (--audit), approved OS/base/Nginx image scans, manual accessibility/security review and rollback. Preserve actual image ID, base digest, wheel lock, code revision, model/reference digests and evidence; candidate manifest explicitly does not claim acceptance. Distribution of an image never includes private model files: provision authorized read-only mounts separately. Production security/capacity and EOSC interoperability remain later phases.

## Packaging correction: non-root source access

The first locked candidate c03bef11c0d0 failed startup because private host context files were copied as root-owned 0600. The Dockerfile now normalizes application source directories to 0755 and files to 0644 inside the image only. A build-time import and post-build non-root, read-only runtime smoke check must pass before a manifest is emitted. Keep host umask 077 and model mounts unchanged. The previous manifest is build evidence only, not a deployable approved image.

Rebuild from the corrected clean revision with the same base digest and original tested image. Add --reuse-release outputs/releases/20261210T185117Z to reuse the existing wheelhouse without PyPI downloads. The builder checks the previous manifest, base image ID, platform, dependency inventory, exact lock and wheel hashes before copying. Use a fresh output directory; keep the prior failed candidate as evidence. Verify new manifest nonroot_runtime_smoke_passed=true and stage the new image before approval. No Chromium, training or production changes needed for this correction.
