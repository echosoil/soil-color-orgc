# Phase 4C.2 — explicit resolution of candidate identities and sources

PR #8 audit: operator reported 284 unambiguous proposals, 246 bare-code + single-suffixed-ID aliases (231 with no other flags), no multiple distinct full suffixes, 14 photo overlaps (one per source), eight conflicting targets between original and September lab workbooks. No assumption that newer laboratory source is correct. All counts operator-reported; no raw files inspected remotely.

Only after confirming the bare and suffixed codes identify the same physical soil sample, run from repository root:

    AUDIT="outputs/validation/expanded-audit-20261201T082328Z"
    OUT="outputs/validation/expanded-resolved-$(date -u +%Y%m%dT%H%M%SZ)"
    python scripts/resolve_expanded_soilvision_dataset.py \
      --audit-dir "$AUDIT" --out "$OUT" \
      --ack-prefix-aliases yes --prefer-gray

Omit alias acknowledgement if identity convention is not confirmed. Omit prefer-gray to keep photo overlaps unresolved. The latter policy selects the one grey-card photo ahead of the one legacy photo before examining prediction errors; both paths retained in provenance. Actual correction success must still be assessed by current extraction. Target conflicts, unknown identities, multiple same-source photos, missing inputs and invalid targets remain excluded. No source modification, training or deployment.

Review resolution-summary.json (aggregate), resolution-provenance.local.json (all source records and chosen representatives), excluded.local.json and manifest_resolved_unreviewed.local.csv. Candidate manifest still has empty group_id and reviewed fields; scientific review required before use. Do not commit local files. Source paths may be absolute.

Optional: copy target-decisions-template.local.csv to a new private decisions CSV, enter source_file, source_sheet and row_ordinal exactly as in target-source-options.local.csv and a reason for every explicitly verified choice. Row ordinal is one-based after dropping blank rows, not physical Excel row number. Blank rows mean no decision; unresolved samples remain excluded. Rerun into a fresh output directory with --target-decisions path/to/decisions.csv. Decisions cannot waive identity, invalid-value or photo flags. Preserve source audit and decisions hashes. For laboratory values requiring a new corrected measurement, update authoritative inputs separately and repeat the audit rather than inventing a source value.

Next: validate reviewed manifest, preserve historical membership and source flags, implement raw-only extraction for legacy photos before model comparison. Do not run current paired extraction indiscriminately on legacy images. No independent holdout claim.
