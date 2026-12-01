# Phase 4C.3 — reviewed expanded feature extraction

Operator-reported resolution produced 529 candidates (447 grey-card source, 82 legacy), 53 excluded codes including eight disputed lab targets. Counts do not independently prove identities or actual successful extraction. No data source or service runtime modifications.

Copy manifest_resolved_unreviewed.local.csv in the chosen expanded-resolved run to manifest_reviewed.local.csv. Review physical sample identity, target units (organic carbon mass percent), photo and group assignments. Set reviewed=yes and nonempty group_id for each approved row; remove unapproved rows from the copied manifest only. Site/campaign groups preferred where known; sample-level only if explicitly justified, not geographic validation. Optional soil_roi / gray_roi may be reviewed before looking at prediction errors. Do not change target, source, path or historical membership: those require re-resolution. Legacy images must not have gray ROI. Keep all provenance private.

    RESOLVED="outputs/validation/expanded-resolved-REPLACE"
    OUT="outputs/validation/expanded-features-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/extract_expanded_soilvision_features.py \
      --manifest "$RESOLVED/manifest_reviewed.local.csv" \
      --resolution-dir "$RESOLVED" \
      --reference data/munsell/rit_munsell.csv \
      --ack-identity-lab-percent-and-groups yes --out "$OUT"

Requires clean tracked checkout and approved reviewed manifest. Checks selected laboratory target, image path/source and historical membership against resolution provenance. Records hashes and software versions. Uses deployed decode_image and analyze_image; raw for every photograph, corrected only for grey source. Duplicate image bytes abort run; resolve identity before rerun. Gray failure does not itself remove usable raw features. Strict service QC may reduce candidate counts. No fitted model or production predictions.

Outputs expanded-feature-summary.json (aggregate cohorts, QC dispositions, warning counts, calibration and target distributions) and paired-features.local.json (private compatible cache). Do not publish cache. Existing compare_soilvision_models.py can consume it for exploratory all-raw and paired comparisons. Next phase will analyze subgroup performance on shared out-of-fold predictions, compare citizen baselines where verified and consider independent validation. Historical test set is not independent. No service image rebuild needed.
