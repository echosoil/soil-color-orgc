# Phase 4C.5c — matched-cohort hybrid regression

Prior successful recovery: 529 raw features, 409 paired; 506 comparable citizen observations, primary SOM/SOC divisor 1.724, alternative 2.0. No new images or lab data required. Use the exact matching existing recovery/model/citizen/resolution/audit runs. The script re-reads original audited workbook bytes, rebuilds citizen rows, validates hashes and checks equality against the previous private citizen cache. No previous model prediction is used as a predictor. Old OOF fold IDs are preserved, but all models are fitted anew on the common subset only, not the larger 529 cohort.

Compare mean and median training-fold baselines, original Munsell heuristic, unmodified converted citizen estimate, and three matched regression families (clipped linear, polynomial ridge, log-polynomial ridge) for citizen-only, image-only raw Lab, and combined features. Identical five outer folds and three shared group-aware inner folds per outer fold; same polynomial degree and alpha grid as existing comparison. Train and tune only inside training folds. Report metrics, concentration ranges, image-source subgroups, and paired MAE differences/wins/ties/losses against corresponding image-only/citizen-only regressions and raw citizen baseline. Repeat for both existing conversion scenarios, without changing samples/folds. Scaling can make the fitted regression insensitive to a constant change of units; this is expected, not evidence that the physical conversion is exact.

Run from clean checkout with validation dependencies:

    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    RESOLVED=outputs/validation/expanded-resolved-20261201T092003Z
    AUDIT=outputs/validation/expanded-audit-20261201T082328Z
    MODELS="$(ls -dt outputs/validation/recovered-models-* | head -n 1)"
    BENCH="$(ls -dt outputs/validation/citizen-comparison-* | head -n 1)"
    HYBRID="outputs/validation/hybrid-models-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/compare_soilvision_hybrid.py \
      --features-dir "$OUT" --models-dir "$MODELS" --citizen-dir "$BENCH" \
      --resolution-dir "$RESOLVED" --audit-dir "$AUDIT" \
      --lab data/lab/test_stat_orgC.xlsx data/lab/test_stat_orgC_v1_enriched.xlsx data/lab/test_stat_orgC_update_2026_09.xlsx \
      --out "$HYBRID"

Select explicit matching paths if latest is not the successful run. Script rejects mismatched hashes or missing files. Share only aggregate hybrid-comparison-summary.json; local predictions private. Old benchmark results must not be directly compared with new fitted models as a controlled common-cohort experiment, because old image models had more training samples. This is exploratory sample-level CV, not independent generalization evidence. Citizen estimates must be independently recorded before lab results; verify protocol. No classification, deployment, container refresh, uncertainty intervals or fitted model release. Next assess uncertainty and applicability before experimental inference.
