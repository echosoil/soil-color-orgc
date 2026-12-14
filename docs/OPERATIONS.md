# SoilVision operations and deployment

Source publication is independent of running a service. Choose the appropriate environment; do not reuse ports, secrets or production infrastructure for tests.

| Environment | Purpose |
| --- | --- |
| Local preview | Unauthenticated loopback 8086 by default; Docker or Uvicorn; no private artifacts required for colour-only smoke |
| Local integrated staging | Independent Compose project soilvision-staging; HTTPS 127.0.0.1:8443 with disposable credentials and CA |
| Restricted pilot | Existing authenticated proxy, private backend bind/port, operator-approved reference and optional models |
| Public or EOSC | Not approved merely by source release; owner, access, capacity, policy, rights and onboarding gates |

## Staging and locked image

Use [staging initialization](service-phase5b-staging.md) with a fresh private state directory or existing valid state. Install requirements-ops.txt and matching Playwright Chromium. Do not disable browser sandbox or TLS verification. Run [locked candidate builder](service-phase5c-release.md) with approved local base digest, previously tested image ID and verified wheelhouse reuse if applicable; keep exact image ID and release-manifest.json. Build and stage the reviewed revision; the floating preview image is not the locked candidate. Use [SOC overlay](service-phase4d-api.md) only with authorized artifacts and reference, exact pins and UID 10001 read access.

Run staging API/browser tests, then [operational assessment](service-phase5d-operations.md) with exact manifest and [bounded admission gates](service-phase5g-admission.md). Preserve evidence privately; repeat small synthetic and larger-image workloads only on staging. Record Python audit and separate OS/base/Nginx scans, manual accessibility, auth, privacy and rollback review. Historical browser TargetClosedError is not a pass; document resolution or remaining gap.

## Restricted pilot promotion

Follow [deployment manager](service-phase5e-deployment.md): capture pilot/staging profiles, prepare promotion with the exact manifest and matching operations evidence, review plan, approve all external gates, apply explicitly, retain rollback profile and previous image. Do not rebuild after testing or prune rollback files. Verify TLS, anonymous denial, model metadata, browser and API smoke, disabled/unavailable modes, hidden metrics, and rollback readiness. No automatic release/deploy coupling.

## Monitoring and resource limits

[Monitoring guide](service-phase5f-monitoring.md) uses a private host-side collector and private textfile exposition; never scrape the public hostname. Application counters reset on restart and do not include upstream rejections. [Admission](service-phase5g-admission.md) allows two active uploads and eight waiters, three-second wait, bounded upload/decode sizes; overload shedding is expected. No hard native-worker deadline, sustained-user capacity or SLA is established by synthetic load. Track actual CPU/memory, queue outcomes, latency, failures, resource recovery and edge metrics separately.

## Security and privacy

No app image persistence is implemented; proxy buffers/logs and client downloads still need policy. Keep credentials, proxy keys, model artifacts and deployment profiles outside Git; use authorized read-only mounts and private evidence paths. Keep /ops/metrics inaccessible externally. Report issues using [SECURITY.md](../SECURITY.md). See [EOSC readiness](eosc-readiness.md); formal acceptance and service commitments remain separate.
