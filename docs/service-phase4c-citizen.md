# Phase 4C.5 — common-cohort citizen comparison

After recovery and current nested model comparison, compare citizen orgC_CS, original formula on current raw features, polynomial ridge and log-polynomial ridge using the exact same observations. Requires operator confirmation that citizen values are organic carbon mass percent, not ordinal categories or organic matter percent. Original workbooks must match audit digests; source row locators checked against resolution provenance. Missing values excluded; conflicting citizen values not silently resolved. Model outputs bound to feature and prediction SHA256; old comparison outputs without prediction digest must be regenerated. Existing OOF predictions are restricted to common subset without refitting. Report aggregate errors, bias, R2, by-concentration ranges and paired wins/losses. No combined model yet; consider only after seeing coverage. No classification.

    AUDIT="outputs/validation/expanded-audit-20261201T082328Z"
    BENCH="outputs/validation/citizen-comparison-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/compare_soilvision_citizen.py \
      --features-dir "$OUT" --models-dir "$MODELS" \
      --resolution-dir "$RESOLVED" --audit-dir "$AUDIT" \
      --lab data/lab/test_stat_orgC.xlsx data/lab/test_stat_orgC_v1_enriched.xlsx data/lab/test_stat_orgC_update_2026_09.xlsx \
      --ack-citizen-and-lab-orgc-mass-percent yes --out "$BENCH"

Use matching run directories, not arbitrary latest files. Outputs citizen-comparison-summary.json (aggregate) and citizen-comparison.local.json (private). No public API change or scientific authorization for deployment. Sample-level CV does not establish independent geographic/camera generalization. Prediction uncertainty and report follow once results reviewed.
