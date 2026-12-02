# Phase 4C.5 — SOC harmonization and citizen comparison

All regression targets are laboratory organic carbon mass percent (SOC). ECHO citizen measurements are reported as soil organic matter (SOM) according to the operator. **Verify the stored orgC_CS values have not already been converted**; column name is not proof. For SOM use SOC = SOM / 1.724; for already converted SOC use identity. Preserve original values and metadata. No unit guessing or double conversion. Compare only comparable dry-soil mass percentages, not ordinal categories. Primary divisor 1.724, alternative 2.0; factors are approximate conventions, not universal constants or fitted parameters. See Pribyl (2010), https://doi.org/10.1016/j.geoderma.2010.02.003. Source workbooks must match audit digests; source locators checked. Missing/conflicting citizen values excluded. Existing nested OOF predictions used without refitting. Each sensitivity scenario uses exactly the same common cohort and predictions. Output models refers to primary scenario; sensitivity contains per-factor metrics, paired wins/ties/losses and range diagnostics. Private rows retain reported quantity, value and converted primary SOC.

    AUDIT="outputs/validation/expanded-audit-20261201T082328Z"
    BENCH="outputs/validation/citizen-comparison-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/compare_soilvision_citizen.py \
      --features-dir "$OUT" --models-dir "$MODELS" \
      --resolution-dir "$RESOLVED" --audit-dir "$AUDIT" \
      --lab data/lab/test_stat_orgC.xlsx data/lab/test_stat_orgC_v1_enriched.xlsx data/lab/test_stat_orgC_update_2026_09.xlsx \
      --citizen-quantity SOM --som-factor 1.724 --sensitivity-factors 2.0 \
      --ack-citizen-and-lab-mass-percent yes --out "$BENCH"

Use SOC instead if stored values are already SOC. No sensitivity conversion in that mode. New CLI intentionally requires explicit stored quantity; prior acknowledgement flag removed. Use matching directories, with prediction hashes. Old model summaries without prediction hashes require rerun. Outputs citizen-comparison-summary.json (aggregate) and citizen-comparison.local.json (private).

Historical scripts now also require declared citizen quantity, e.g.:

    PYTHONPATH=src python scripts/presentation/01_orgc_lab_vs_cs.py --citizen-quantity SOM --som-factor 1.724
    CITIZEN_QUANTITY=SOM SOM_FACTOR=1.724 bash scripts/presentation/07_make_report.sh

The historical presentation compares different cohorts and is not the common-cohort benchmark. Regenerate old reports before citing citizen error metrics. Direct SOC formula and laboratory targets unchanged. Historical report uses primary scenario only; sensitivity analysis is in new benchmark. Avoid overwriting old evidence (archive output first).

No public predictions yet. Munsell lookup remains for characterization; analyze_image can now extract Lab with no reference for future standalone regression inference. API still requires reference for colour service, still disables carbon inference; web text explains why. Future model output should include predicted SOC and derived SOM (factor 1.724, no clipping; withhold impossible >100% SOM); intervals, model version, QC and conversion metadata once validated. No classification.
