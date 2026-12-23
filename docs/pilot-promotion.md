# Restricted SOC pilot update

Before checking out this change, preserve any authorised reference outside Git.
Switching branches removes the previously tracked data/munsell/rit_munsell.csv.
Check its SHA256 against your approved record, keep it readable by UID 10001,
update SOIL_COLOUR_REFERENCE in both deployment profiles and rebind the
existing services to that file before using the image-only switch.
Never use a synthetic reference for actual samples. Review past archives separately.

Build a locked candidate from a clean checkout. Use trusted local evidence only.
With the staging profile exported, run the exact candidate on loopback staging.
The following commands generate real staging load and restart the staging backend.
Use a fresh output directory and set RELEASE to the candidate directory.

```bash
set -e
EVIDENCE="$PWD/outputs/operations-evidence/$(date -u +%Y%m%dT%H%M%SZ)"
args=(--soc-release "$SOILVISION_SOC_RELEASE_ID" --release-manifest "$RELEASE/release-manifest.json" --ack-staging-load yes)
python scripts/assess_soilvision_operations.py "${args[@]}" --require-queue --max-concurrency 16 --restart --audit --out "$EVIDENCE/small"
python scripts/assess_soilvision_operations.py "${args[@]}" --image-scale 4 --max-concurrency 8 --out "$EVIDENCE/large"
```

All small requests through concurrency 8 and large through 2 must succeed.
Higher rounds may shed load with 503. Review the actual counts and latency.
These direct backend checks exclude edge capacity. Review OS, proxy, access,
reference rights and outstanding release gates separately. The verifier checks
input fingerprints and local image identity, not bit-identical rebuilds or signatures.

In a fresh shell export the **pilot** profile, including both SOC file paths,
pins, reference and proxy key path. Set RELEASE and EVIDENCE to the same absolute
directories. Run one operator at a time with the local Docker context.

```bash
python scripts/pilot_release.py "$RELEASE/release-manifest.json" "$EVIDENCE"
```

Only after review, repeat with --apply-reviewed-pilot. Requires an existing
healthy loopback SOC pilot using the same Compose settings. Expect brief downtime.
The script tags the previous image, checks Docker health and model metadata,
and attempts recovery on failure. Verify authenticated edge access afterwards.
Persist the successful image tag in your private pilot profile. For manual recovery
export SOILVISION_IMAGE with the printed rollback tag and run
`docker compose -p soilvision-pilot -f docker-compose.pilot.yml -f docker-compose.soc.yml up -d --wait --no-build --pull never`.
Check health and metadata again. Image rollback cannot repair missing bind mounts.

Load ops/pilot.rules.yml only for a monitored SOC pilot labelled pilot with
collection at least once per minute. Check with promtool check rules before reload.
Investigate stale collection or health first, then model pins, queue depth and
rejections. For external availability also probe authenticated HTTPS /health
through the edge every minute and alert after two consecutive failures.
