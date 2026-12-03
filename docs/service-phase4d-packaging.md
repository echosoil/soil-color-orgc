# Phase 4D.1 — frozen experimental SOC artifacts

The final candidates are log-target ridge with degree 1/2 Lab polynomial features and additive unscaled texture indicators for the enhanced model. The same alpha grid and clipped MAE are used for proper-training inner GroupKFold. One deterministic 75/25 group split (seed 42, sorted sample IDs) is created on the full raw cohort, then restricted to the complete 507-sample descriptor cohort. Thus no group crosses training/calibration even between modes. No citizen SOM, structure or earlier prediction values enter fitting. Do not refit after calibration.

Basic default 90% absolute residual; enhanced default 90% prediction-scaled; 95% upper-heavy research interval for both, calibrated separately on each final model. The 95% asymmetric method for full-cohort basic is a packaging choice informed by the matched exploratory investigation, not independently evaluated on that final cohort. Physical endpoints for unavailable one-sided quantiles. Global and pooled same-texture neighbour thresholds calibrated using reserved features only. Rare/unseen/missing texture or unavailable local threshold routes to basic; unusual colour warns but does not silently change estimator. Routing/subgroups have no conditional coverage guarantee. The >4% predicted SOC warning is exploratory. SOM is derived by 1.724; physically impossible conversions return null, conversion uncertainty not included.

Artifacts are transparent JSON: polynomial powers, feature scaler, ridge coefficients, category vocabulary, target transform, interval constants and standardized training colour reference vectors. The latter are individual training-derived data, even without identifiers or targets. Keep the whole output directory private, do not commit, publish, or serve static downloads. Only trusted, pinned SHA-256 artifacts should be loaded. No pickle or executable code in artifact; runtime module uses only standard library. No service integration yet.

Run from repository root with clean tracked checkout:
    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    MODELS="$(ls -dt outputs/validation/recovered-models-* | head -n 1)"
    DESCRIPTORS="$(ls -dt outputs/validation/descriptor-audit-* | head -n 1)"
    BASIC_U="$(ls -dt outputs/validation/uncertainty-* | head -n 1)"
    EXT_U="$(ls -dt outputs/validation/descriptor-uncertainty-* | head -n 1)"
    REPORT="$(ls -dt outputs/validation/scientific-report-* | head -n 1)"
    PACKAGE="outputs/validation/soc-package-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/package_soilvision_soc.py \
      --features-dir "$OUT" --models-dir "$MODELS" --descriptors-dir "$DESCRIPTORS" \
      --uncertainty-dir "$BASIC_U" --extended-dir "$EXT_U" --report-dir "$REPORT" \
      --ack-experimental-private-artifacts yes --out "$PACKAGE"

Select exact successful inputs from reviewed report, not arbitrary latest runs. The CLI verifies report bytes and selected aggregate links and rehashes the private feature, model-prediction and descriptor-match inputs. Output basic-soc-model.local.json, enhanced-soc-model.local.json, model-partitions.local.json and model-package-summary.json. Share summary only. Portable JSON prediction and interval parity checked against fitted sklearn model on supported cohort rows, and loader/route smoke check on synthetic Lab. Calibration diagnostics are in-sample (not external validation). Review split, constants, parity and provenance before API integration. No container rebuild, independent validation or public release in this phase.
