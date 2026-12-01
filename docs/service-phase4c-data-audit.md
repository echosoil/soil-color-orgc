# Phase 4C.1 — expanded laboratory/photo inventory

Historical presentation experiment operator-reported 537 usable samples (486 train, 51 test; 455 grey requested with unknown success, 82 legacy). Recent Phase 4B 256 codes are all present in historical export; 281 additional historical codes; 28 of the historical 51 test codes participated in recent exploratory validation. Eight common targets differ. Historical / recent counts above 4%, 8%, 15%, 25%: 133/69, 46/19, 16/6, 4/3. Historical polynomial ridge CV RMSE 3.474 pp; held-out RMSE 2.215 pp, R2 0.601. Different features, targets and splits preclude direct comparison. These are operator-reported aggregate results, not independently reproduced.

Run from repository root in the existing validation environment:

    OUT="outputs/validation/expanded-audit-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/audit_expanded_soilvision_dataset.py \
      --lab data/lab/test_stat_orgC.xlsx \
            data/lab/test_stat_orgC_v1_enriched.xlsx \
            data/lab/test_stat_orgC_update_2026_09.xlsx \
      --gray data/samples/with_gray --legacy data/samples \
      --historical-features outputs/model_experiment/model_experiment_features.csv \
      --historical-split outputs/model_experiment/model_experiment_split.csv \
      --recent-manifest outputs/validation/manifest_sample_level.csv \
      --out "$OUT"

Uses existing workbook reader (enriched sheet if present, otherwise first sheet) and records source workbook, sheet and row ordinal after dropping empty rows (not Excel physical row number). Only ID and laboratory target used, never stale image features. Four-letter prefixes with optional numeric hyphen suffix are deliberately conservative. Other codes and unsupported formats are inventoried for manual review. No implicit later-workbook precedence. Identical targets within 1e-6 pp may be proposed; multiple full IDs, invalid values, source disagreements, changed historical/recent targets and multiple photos are flagged rather than silently resolved. The proposed manifest is NOT approved for training; group ID and reviewed are blank. All candidate paths and values stay in private local output. Review source files and resolve identity/units/target discrepancies explicitly; where multiple photos exist, select a representative image without looking at prediction error. All source data unchanged. Do not commit private outputs.

Next step: approve a reviewed manifest with source provenance, grouping and image-source flags; implement raw-only handling for legacy photos in the validation engine before running expanded extraction (existing extract_pairs attempts grey correction for every row). Keep historical test membership for comparability, but do not call it independent. New samples from historical dataset already participated in the old experiment, so a genuinely independent/site-separated holdout still needed. No deployed API or model changes in this phase.
