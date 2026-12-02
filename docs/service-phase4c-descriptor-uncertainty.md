# Phase 4C.6e — matched uncertainty and asymmetric intervals

Four candidates on the identical 507 complete samples: raw Lab and raw Lab+texture, each ordinary and log-target ridge. Same candidate grids and outer fold IDs as Phase 4C.6d. Proper training 75% of each outer training set by groups (fixed seed 42+fold), calibration 25%, held-out outer test. Three shared inner group folds for tuning clipped MAE. No citizen SOM or structure predictor. No previous predictions used for fitting.

Compare symmetric absolute and prediction-scaled intervals, asymmetric equal tails, and asymmetric upper-heavy tails at 80/90/95% nominal coverage. One-sided scores are max(0,p-y) and max(0,y-p); use calibration group maxima and finite-sample quantiles at 1-alpha_lower and 1-alpha_upper. For upper-heavy, allocate 75% of total alpha to lower misses and 25% to upper misses (e.g. at 90%, 7.5% and 2.5%); this allows a narrower lower bound and more conservative upper bound, not a guarantee of narrower total width. Union bound gives marginal simultaneous group coverage under exchangeability. If finite quantile unavailable, use physical endpoint 0 or 100, recorded as null quantile. No post-hoc tail tuning. Report widths, coverage, lower/upper misses, texture, measured and predicted SOC bins, image sources and domain subgroups. Pooled outer estimates descriptive only.

Applicability: standardize Lab on proper training, global mean 5-neighbour distance and calibration 95% group-max threshold as in Phase 4C.6. Additional within-texture mean 5-neighbour distance using same scaler and only proper-training neighbours of matching texture; minimum 10 training groups, a fixed heuristic. Pool eligible calibration distances across supported textures to obtain a 95% group-max threshold. Unseen, low support or unavailable threshold are explicit states, not silently trusted. Enhanced domain warning if global or texture check fails. No conditional or category-specific coverage guarantee. Unknown/missing texture fallback to separately calibrated full-cohort image-only model belongs to future service, not this experiment.

Run from repository root with clean tracked checkout:
    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    MODELS="$(ls -dt outputs/validation/recovered-models-* | head -n 1)"
    DESCRIPTORS="$(ls -dt outputs/validation/descriptor-audit-* | head -n 1)"
    EXTENDED="$(ls -dt outputs/validation/descriptor-models-* | head -n 1)"
    UNCERTAINTY="outputs/validation/descriptor-uncertainty-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/evaluate_soilvision_descriptor_uncertainty.py \
      --features-dir "$OUT" --models-dir "$MODELS" --descriptors-dir "$DESCRIPTORS" \
      --comparison-dir "$EXTENDED" --out "$UNCERTAINTY"

Select exact matching successful directories if newest is not correct. Verifies previous feature, model, descriptor and ablation evidence hashes and matched rows. Share aggregate descriptor-uncertainty-summary.json only; private descriptor-uncertainty-predictions.local.json contains identities, targets, partitions and intervals. No new data, image processing or service refresh. Final basic model on 529 observations will need its own frozen training/calibration split; do not transfer matched-cohort quantiles or use pooled OOF residuals as independent final calibration. Next consolidate scientific report, then package selected experimental estimators and validate on independent samples.
