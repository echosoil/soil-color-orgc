# Phase 5F — private monitoring and observability

The existing protected /ops/metrics remains JSON by default; ?format=prometheus returns Prometheus text 0.0.4. No new public path, listener, dependency or Docker socket mount. Both formats must remain blocked at the authenticated public/staging edge (404); direct backend requests without trusted proxy proof get 403 except minimal /health. Do not configure Prometheus to scrape the public hostname. The collector reads the proxy key inside the selected container and performs a fixed internal loopback request via docker exec. Never put the key into Prometheus labels/configuration or print it.

Metrics:
- Application HTTP counts and cumulative duration histogram by fixed route/status; no arbitrary URL, query, user ID, image, model coefficients or coordinates. Scrapes are excluded.
- Admitted uploads (including body read), configured slots and application admission rejections.
- Fixed colour quality and carbon model outcome buckets. One-hot carbon availability and process uptime.
- Host-side collection success/freshness, Docker health, restart count, configured CPU/memory, sampled CPU and memory percentage.
- Application counters reset on restart; use rate/increase. No Nginx 429 or Uvicorn pre-ASGI 503 counts in application metrics. No peak memory or SLA claims. Colour quality is not scientific accuracy.

## Build and stage

This PR changes runtime code, so rebuild a locked candidate using scripts/build_soilvision_release.py with the previously approved base, original tested image and --reuse-release pointing to the last corrected release (same dependency lock). Use a new output directory. Capture existing staging profile using deployment manager, then update the image through the documented staging Compose procedure with existing deployment.env and explicit selected candidate image. Verify exact manifest and frozen release. Re-run local operational assessment with --release-manifest, --restart and --audit; browser deferred. Production unchanged until reviewed promotion.

## Local collection test

    M="$HOME/.soilvision-monitoring"
    mkdir -p "$M"
    chmod 700 "$M"
    python scripts/collect_soilvision_metrics.py --target staging --textfile-dir "$M"
    cat "$M/soilvision_staging.prom"

Run twice after a synthetic API analysis. Verify request counters, histogram count and successful model state. Stop/restart only staging if approved to verify failure replacement and counter resets; a failed collection atomically replaces old metrics with up=0 rather than leaving stale success. Collector exits nonzero if either application or resource scrape fails. This command requires Docker privileges; do not grant them to node_exporter or Prometheus. No persistent uploads, credentials or per-sample telemetry.

## Connect to existing monitoring

Use the approved node_exporter textfile collector directory on the application host, readable by its service account and writable only by authorized collector operator. Do not expose it through a web server. The above private test directory is not automatically readable by node_exporter. Use a host scheduler (e.g. existing operator cron every minute) with absolute interpreter/repository paths and approved output directory; prevent overlapping jobs. A separate .prom file per instance labels all series with soilvision_instance=staging/pilot. Do not scrape multiple copies of the same files. No monitoring infrastructure installed by this PR.

Example PromQL (tune initial thresholds after baseline; not SLA):
- Collector failure: soilvision_collector_up == 0
- Missing/stale collector: absent(soilvision_collector_timestamp_seconds{soilvision_instance="pilot"}) or (time() - soilvision_collector_timestamp_seconds{soilvision_instance="pilot"} > 180)
- Model unavailable: soilvision_model_state{state="unavailable"} == 1
- Expected pilot SOC not loaded: soilvision_model_state{soilvision_instance="pilot",state="experimental"} != 1
- Application admission rejection: rate(soilvision_upload_busy_total[5m])
- Successful analysis p95: histogram_quantile(0.95,sum by (le,soilvision_instance)(rate(soilvision_http_request_duration_seconds_bucket{route="/api/v1/analyze",status="200"}[5m])))
- Application errors: sum by (soilvision_instance)(rate(soilvision_http_requests_total{status=~"5.."}[5m]))
- Resource scrape failure: soilvision_collector_resource_up == 0
- Sampled memory pressure: soilvision_container_memory_percent > 80

Separately monitor external HTTPS with authorized blackbox probe and edge 429/5xx aggregate counters if available; do not log personal query strings or uploads. Model health means availability, not laboratory validation. Confirm routing, access policy, alerts, retention, support and operational ownership before formal service acceptance. EOSC federation deferred.
