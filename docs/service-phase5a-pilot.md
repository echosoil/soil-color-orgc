# SoilVision Phase 5A — restricted pilot deployment

Scope: colour characterization, not carbon prediction. This is an operator-controlled restricted pilot, not a public production release, certification, EOSC onboarding or acceptance. Quanta approval, authorized reference rights (including service use), privacy review and access policy are required before exposure. Do not assume that the RIT CSV software-repository presence establishes its data licence. No private lab data or photographs in the container. Use existing local mode for development only.

## 1. Local tests and image evidence

From a clean checkout of the reviewed revision, use the existing validation venv:
    
    python -m pip install -r requirements-validation.txt pytest httpx
    PYTHONPATH=src python -m pytest -q tests

Build an image tagged by commit. Existing ranges are NOT a hashed dependency lock. Record the resolved image ID and installed dependency set, scan the actual image with the organization's approved vulnerability scanner (including OS packages and Python packages), and retain an approved immutable image for rollout/rollback. Do not claim reproducible rebuilds from these ranges.

    REV="$(git rev-parse HEAD)"
    export SOILVISION_IMAGE="soilvision:pilot-${REV:0:12}"
    docker build -f Dockerfile.service -t "$SOILVISION_IMAGE" .
    EVIDENCE="$PWD/outputs/pilot-evidence/$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -p "$EVIDENCE"
    docker image inspect "$SOILVISION_IMAGE" --format '{{.Id}}' > "$EVIDENCE/image-id.txt"
    docker run --rm --entrypoint python "$SOILVISION_IMAGE" -m pip freeze > "$EVIDENCE/dependencies.txt"
    docker run --rm --entrypoint python "$SOILVISION_IMAGE" -m pip check

For repeat deployment use the same approved image ID/digest, not another build with the same tag. An approved hash-pinned dependency lock and base image digest, vulnerability assessment and retest remain release gates before broader use. The pilot compose will not pull or build an image.

## 2. Local restricted pilot smoke test

Stop any foreground Uvicorn or preview compose project using port 8086 first. Use a synthetic reference for isolated smoke testing unless authorized to use the actual CSV. The authorized reference file must be readable by container UID 10001. The proxy key is not a user's password; it authenticates the trusted reverse proxy to the app. Never send it to users or commit it.

    export SOIL_COLOUR_REFERENCE="$PWD/data/munsell/rit_munsell.csv"
    export SOILVISION_BIND_IP=127.0.0.1
    export SOILVISION_PROXY_KEY_PATH="$HOME/.soilvision-pilot/proxy-key"
    umask 077
    mkdir -p "$(dirname "$SOILVISION_PROXY_KEY_PATH")"
    (set -C; python -c 'import secrets; print(secrets.token_hex(32))' > "$SOILVISION_PROXY_KEY_PATH")
    # Container UID 10001 must read the bind-mounted file. The private parent
    # directory must remain mode 0700. Coordinate with admin on shared hosts.
    chmod 700 "$(dirname "$SOILVISION_PROXY_KEY_PATH")"
    chmod 444 "$SOILVISION_PROXY_KEY_PATH"
    docker compose -p soilvision-pilot -f docker-compose.pilot.yml up -d
    docker compose -p soilvision-pilot -f docker-compose.pilot.yml ps
    curl -fsS http://127.0.0.1:8086/health
    curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8086/
    python scripts/check_soilvision_pilot.py --base http://127.0.0.1:8086 --key-file "$SOILVISION_PROXY_KEY_PATH"

The unauthenticated health endpoint returns only status, and root/API/docs/metrics must return 403 without correct proxy proof. Script uses a synthetic photograph and sends the key only to a literal loopback URL. It must not be used against the public hostname. No credentials in evidence. If key file exists, reuse it; the noclobber command fails rather than overwriting it. Keep the directory private, or have administrator provision UID-specific access via ACLs. On a shared host, the administrator must assess Docker access and bind-mount permissions. Never paste the key in chat.

## 3. Reverse proxy administrator

Templates in deploy/nginx are examples, not active config. Configure DNS/TLS for soilvision.quanta-labs.com, individual pilot accounts using htpasswd, and replace placeholders. Keep the proxy include containing the key restricted to administrators; install key securely out of band. All user requests, including docs and health, must pass Basic authentication over HTTPS at the edge; overwrite incoming proxy key, strip user Authorization, do not let clients choose upstream. Backend metrics are blocked at edge; administrator can scrape via a private authenticated path. Rate/connection limits are initial per-IP values, not per-user quotas; shared NAT clients share limits. Disable access logs and review error logs, body buffering, swap, crash dumps, and retention on both hosts. App metrics contain fixed routes/status and duration only, reset on restart. They do not measure users or SLA.

If Nginx is on a separate machine, set SOILVISION_BIND_IP to the application host's private interface and update proxy_pass to that IP. Restrict backend TCP/8086 to Nginx at network/firewall level, verify from an unauthorized host. The backend proxy proof and HTTP body must traverse a trusted encrypted link (private TLS or approved encrypted tunnel) when crossing machines; ordinary private IP does not alone establish confidentiality. Prefer a colocated proxy or tunnel preserving loopback binding. Do not expose 8086 to the internet. Disable direct forwarding of the proxy key to other upstreams. Nginx administrator validates config with nginx -t and reloads only after approvals. No changes to existing ECHOREPO Nginx hosts.

## 4. Acceptance evidence

- Unit tests and local pilot smoke pass, container healthy and exact image ID recorded.
- Confirm uncredentialed HTTPS root, assets, docs, API, health rejected at edge (401); authorized browser and API succeed. Uncredentialed direct backend returns 403 except minimal health. Proxy key never in responses or logs.
- Test valid JPEG/PNG, grey inspection and manual selection, invalid MIME, oversized body, rejected malformed image, rate limiting and parallel clients. Do not run load tests against production without approval. Check browser downloads and no third-party requests.
- Confirm HTTPS, certificate, no caching of result, required security headers, no upload persistence in application or proxy; audit proxy error logs and temporary storage. Test restart and rollback. Record measured latency and memory under approved load, not just configured limits.
- Confirm rights to use reference, operator/controller responsibilities, privacy notice, support contact, incident handling, access/retention policies, operational ownership and sustainability.
- Before broader public access, complete pinned dependency/base-image build, security scanning, worker isolation/hard processing deadline assessment, rate/capacity and availability tests, appropriate authentication/AAI policy, support and service-management documentation.

Stop only the pilot if necessary:

    docker compose -p soilvision-pilot -f docker-compose.pilot.yml down

Rollback to the previously approved image and matching configuration by changing SOILVISION_IMAGE, verifying ID, and running up -d. Do not change reference silently; compare hash on authorized health endpoint. No automatic database migration or persisted uploads exist. Keep a record of approval and configuration revision. Do not increase RO4-4 integration count without formal EOSC acceptance.
