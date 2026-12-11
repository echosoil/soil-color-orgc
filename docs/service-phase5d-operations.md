# Phase 5D — local operational validation

PR #23 is stacked on PR #22 pending locked release acceptance. No production changes. The existing authenticated pilot on port 8086 is distinct from localhost staging on 8443. Never benchmark the live endpoint. The previous staging suite measured colour only; this runner explicitly exercises colour, basic SOC, enhanced SOC, enhanced SOC with grey correction and texture fallback using synthetic images.

## Preconditions
- Existing isolated staging stack, with the reviewed SOC overlay and authorized matching reference. Use exact approved artifacts; no retraining.
- Prefer the locked candidate from PR #22. If unavailable, run preliminary baseline checks on the already tested staging image and do not claim locked-release validation.
- Existing operator environment: httpx, optional pip-audit. Run only on a host where the operator is authorized to exercise staging. No other staging users during tests. The runner verifies Compose labels and localhost port isolation before load; it checks non-root UID, read-only root, capability drop, no-new-privileges, resource limits and read-only mounts.
- Test browser separately with scripts/check_soilvision_browser.py and the existing staging runner; previous TargetClosedError remains unresolved until reproduced and fixed or documented manual acceptance. No browser dependency for this capacity runner.

    EVIDENCE="outputs/operations-evidence/$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/assess_soilvision_operations.py \
      --soc-release soc-v1-experimental-078a63fb498fb527 \
      --ack-staging-load yes --max-concurrency 16 --restart --audit --out "$EVIDENCE"

To validate a locked release add --release-manifest "$RELEASE/release-manifest.json" (must match running staging image ID). Start with concurrency 16 or lower. Once reviewed, repeat with --max-concurrency 50 for an intentionally bounded overload exercise (up to 100 synthetic requests in each round). It is NOT a 50-user service acceptance test. Direct backend bypasses edge, expected 503 overload shedding; low-concurrency rounds require all successes and every round must have some successes without unexpected errors. Review per-mode counts, successful throughput, latency, rejection fraction and resources. A pass at 50 offered requests is not 50 successful concurrent users. Separate sustained authenticated end-to-end testing and capacity plan must be agreed with service owner/Node. Do not remove edge limiter to force an apparent pass.

The runner optionally restarts only verified staging backend and measures return of the exact model release over verified local HTTPS. It records Python advisory audit separately, with skipped packages/findings explicit. Use the organization's approved scanner on the exact application and Nginx image IDs for OS/base and other packages; assess findings and record remediation or explicit risk acceptance. Do not claim a clean scan from pip-audit alone. Review proxy temporary storage, logs, encrypted backend link, network access, image decoder isolation/hard deadline, rollback, incident management, accessibility and privacy with operator. Current processing limits and restart behavior are not an SLA.

Share operations-summary.json only. No raw photos, prediction records, proxy key, passwords or environment dumps in aggregate evidence. No formal EOSC acceptance or RO4-4 increment. Security assessment and production capacity remain open until approved evidence exists.
