# Phase 5E — private deployment management

PR #25 brings the already merged stacked PR #23 operational scripts into main and adds a deployment profile CLI. No production changes are performed by this PR. No EOSC registration or Chromium required.

Operator operational report: exact corrected image sha256:48e83d317b69537e702697abb0b86c7d42fad7bee635644787706a322cdc4869, 19 PASS, 2 NOT_RUN, 0 Python advisory findings/skips, 2.02 s restart recovery, 20/20 success at concurrency 1 and 2, 5/20 at 4, 3/20 at 8, 4/32 at 16 (expected shedding). Synthetic direct backend only; no SLA or independent security acceptance. No automatic increase in concurrency.

The CLI captures existing running container configuration without storing proxy key contents, passwords or images. Profiles are private JSON (0600), store exact image identities and approved paths/hashes, and must remain outside Git. Existing staging and pilot infrastructure, network binding, key, reference and Compose project are preserved. No public/wildcard bindings. Compose ignores stale SOILVISION/SOIL_COLOUR/COMPOSE exports and repo .env. Requires existing running pilot and staging, local Docker and Python 3.11+. Does not provision new infrastructure. If target is not running, recover manually using saved profile details and existing documented Compose procedure. Retain the previous local image and model files; do not prune.

## Capture and prepare (no deployment)

    D="$HOME/.soilvision-deployments/$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/manage_soilvision_deployment.py capture --target pilot --out "$D/pilot-before.json"
    python scripts/manage_soilvision_deployment.py capture --target staging --out "$D/staging.json"
    python scripts/manage_soilvision_deployment.py prepare-promotion --pilot "$D/pilot-before.json" \
      --staging "$D/staging.json" --manifest "$MANIFEST" --evidence "$OPERATIONS" --out "$D/pilot-candidate.json"
    python scripts/manage_soilvision_deployment.py plan --profile "$D/pilot-candidate.json"

MANIFEST must be the corrected release manifest and OPERATIONS the corresponding operations-summary.json, not older evidence. Prepare checks identity, manifest digest, reference/model release, nonroot runtime, Python audit, restart and low-concurrency evidence. It does not certify external security or independently authenticate local evidence. Review all remaining gates and approve restricted pilot use: reference/model rights, access policy, external TLS/proxy/firewall, manual UI and OS/base/Nginx vulnerability review. No public access.

## Apply and rollback (explicit operator action)

    python scripts/manage_soilvision_deployment.py apply --profile "$D/pilot-candidate.json" \
      --rollback-out "$D/rollback.json" --ack-restricted-deployment yes

Before apply, saves current deployment profile to a new file, tags exact image ID locally, invokes only selected Compose project with no build/pull, and checks runtime model metadata via the existing container proxy key (not printed). No automatic rollback; on failure inspect logs and recover. Verify live authorized HTTPS browser/API, anonymous 401, hidden metrics and preserved upstream connectivity. Rollback while target is running:

    python scripts/manage_soilvision_deployment.py apply --profile "$D/rollback.json" \
      --rollback-out "$D/before-rollback.json" --ack-restricted-deployment yes

If container exited, the capture guard prevents automated apply; use original Compose instructions and saved profile values, matching exact old image and overlay. No load tests on production. Automated browser tests, representative sustained capacity and OS/base/Nginx scan remain outstanding. Monitoring is next; EOSC federation deferred.
