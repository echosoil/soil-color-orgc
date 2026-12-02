# Phase 4C.6d — matched categorical feature ablation

Use the verified recovery cache (529 raw observations), original recovered image model fold labels, and PR #15 descriptor audit (507 complete observations). No new QR alias approvals or category regrouping. Five structure and eight texture labels in the supplied audit, including explicit other. Missing/conflicting/unmatched descriptors excluded from this matched comparison only. Retain the full 529-sample image-only estimator as a separate future option.

Seven predictor combinations: texture, structure, both descriptors, raw Lab, Lab+texture, Lab+structure, Lab+both. For each compare ordinary and log-target ridge (14 fitted candidates), plus mean and median training-fold baselines. Polynomial degree 1/2 for Lab only, followed by standardization. Add unscaled one-hot indicators for each descriptor, no interactions or ordinal encoding. Alpha grid .1/1/10/100. Encoder vocabulary learned in each fit; unknown labels encoded all-zero for that field, tracked on outer test observations. No category selection using laboratory outcomes. Shared five original outer group folds, three inner group folds and clipped MAE tuning. Refit image-only on the identical complete cohort; do not compare directly with larger-cohort metrics. No citizen SOM, previous prediction values, Munsell label, coordinates or other canonical fields in training.

From clean repository checkout:
    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    MODELS="$(ls -dt outputs/validation/recovered-models-* | head -n 1)"
    DESCRIPTORS="$(ls -dt outputs/validation/descriptor-audit-* | head -n 1)"
    EXTENDED="outputs/validation/descriptor-models-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/compare_soilvision_descriptors.py \
      --features-dir "$OUT" --models-dir "$MODELS" \
      --descriptors-dir "$DESCRIPTORS" --out "$EXTENDED"

Select exact matching successful paths if latest is not it. The CLI verifies prior feature, model and descriptor hashes, cohort counts, resolution evidence and identities. Original samples.csv need not be reread; its digest and validated descriptor snapshot are retained from the audit. No raw image decoding. Output descriptor-comparison-summary.json (aggregate) and descriptor-predictions.local.json (private). Share aggregate only. Report point metrics, source subgroups, high-SOC errors and bias, unseen categories, paired MAE changes and win/tie/loss counts on shared observations. High-SOC bins use measured lab SOC retrospectively, not as a service routing rule.

The descriptor collection protocol must be independent of lab results and reproducible at inference. Small categories and high-carbon subsets are exploratory; no formal equivalence or independent generalization claims. If an extended model improves accuracy, evaluate its own disjoint calibration/test uncertainty and domain checks before packaging. Preserve standalone image-only mode and define missing/unseen descriptor fallback at deployment. No service changes, model release, classification or Docker rebuild.
