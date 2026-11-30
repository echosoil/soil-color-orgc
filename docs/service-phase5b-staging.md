# Phase 5B — localhost-only integrated staging

Independent compose project soilvision-staging, only 127.0.0.1:8443 published. Backend has no host port. No changes to pilot on 8086 or ECHOREPO. Local Nginx reproduces Basic authentication, trusted proxy key, HTTPS, 8 MiB request cap, proxy streaming, 12 uploads/min with burst 4, connection limit 6 and hidden ops endpoint. Local CA and generated credentials are disposable, never production credentials. TLS is verified by the API runner against the generated CA, never by disabling verification. Internal staging Docker bridge is not a cross-machine secure link. No production DNS or certificate verification.

## Start

    cd ~/soil-color-orgc
    export SOILVISION_STAGING_DIR="$HOME/.soilvision-staging"
    python scripts/init_soilvision_staging.py --state-dir "$SOILVISION_STAGING_DIR"
    export SOIL_COLOUR_REFERENCE="$SOILVISION_STAGING_DIR/synthetic-reference.csv"
    REV="$(git rev-parse HEAD)"
    export SOILVISION_IMAGE="soilvision:staging-${REV:0:12}"
    docker build -f Dockerfile.service -t "$SOILVISION_IMAGE" .
    docker compose -p soilvision-staging -f docker-compose.staging.yml up -d --wait
    docker compose -p soilvision-staging -f docker-compose.staging.yml ps

If state exists, reuse it (cert expires after 14 days) or choose a new state directory and recreate staging; do not overwrite secrets. OpenSSL needed. Keep state directory 0700 outside Git. A single synthetic reference is default; optional authorized real reference via SOIL_COLOUR_REFERENCE permits meaningful Munsell matching. Synthetic reference is NOT a real colour standard. Default Nginx tag is floating; actual image IDs are recorded, not a locked build. Do not expose 8443 on other interfaces.

Test TLS and login (curl prompts for password):

    curl --cacert "$SOILVISION_STAGING_DIR/ca.crt" -i https://127.0.0.1:8443/
    curl --cacert "$SOILVISION_STAGING_DIR/ca.crt" --user staging https://127.0.0.1:8443/health

First should return 401. Password resides in "$SOILVISION_STAGING_DIR/password"; read locally only. For Windows browser forward remote port 8443 with VS Code, open https://localhost:8443. Verify fingerprint and trust only the staging CA in a disposable test browser/profile (or use the automated isolated browser below). Do not install the CA system-wide unnecessarily. Remove it after testing. Never share ca.key, server.key, proxy-key or password.

## Operational runner

    python -m pip install -r requirements-ops.txt
    python -m playwright install chromium
    OUT="outputs/staging-evidence/$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/validate_soilvision_staging.py --out "$OUT" --browser --restart --audit

Run exclusively on staging host, with no concurrent manual uploads. Browser installation may require administrator-provided OS libraries; see Playwright install-deps guidance. Audit requires internet for advisory queries; omit --audit if unavailable, report NOT_RUN. --restart explicitly restarts only the staging backend. Without --browser or --restart those checks are NOT_RUN, not passes. Default backend benchmark 12 requests at 2 concurrent clients; optionally --requests 24 --concurrency 4 (hard bounded). Run one staging suite at a time, not against production. API requests paced to allow edge rate tokens to refill; rate-limit exercise is last before a cooldown. Backend benchmark runs inside staging container, bypassing edge limiter, using synthetic image and mounted key; measure successful latency separately from rejected requests. CPU/memory snapshots are sampled, not peak instrumentation. Report no capacity/SLA guarantee.

Evidence JSON/Markdown, image identities, resolved Python dependencies and optional pip-audit advisory output. No passwords, proxy keys, raw photos, lab values or request bodies in evidence. Audit only Python dependencies in actual image; OS/base-image and Nginx scanning remain separate organizational gates. Audit exit status and skipped packages reported; no claim of absence of vulnerabilities. Browser test uses an isolated Chromium context, ignores certificate errors ONLY for the fixed local staging origin after verified API TLS check, blocks any other network origin. Manual browser acceptance still needed. Never use these trust settings on public service.

## Stop / next gates

    docker compose -p soilvision-staging -f docker-compose.staging.yml down

Do not run down on other projects. Keep approved evidence; dispose of local staging keys/CA when no longer required. This does not change public DNS, Nginx or production credentials. Repeat restricted external acceptance after administrator finishes: certificate trust, access controls, firewall, encrypted backend link, upload/rejection, no caching, approved rate/capacity, logs/privacy, recovery, reference rights, sustainability and security review. No EOSC integration claim.
