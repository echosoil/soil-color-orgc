# Scientific scope and experimental SOC model card

## Intended use and non-use

SoilVision supports exploratory image-based soil colour characterization and evaluation of the relationship between colour, texture and lab-measured SOC. It does not measure chemical carbon directly. A nearest Munsell chip describes colour, not carbon concentration. Do not use the service alone for laboratory replacement, regulatory thresholds, carbon credits or management prescriptions.

## Colour workflow

Decode supported images with orientation and size checks, select soil ROI, optionally apply eleven-patch grey correction, mask pixels and calculate representative CIE Lab; compare with the authorized Munsell reference via DeltaE2000. Quality thresholds are heuristics. Applied grey correction does not prove a real calibration card was present or absolute colour accuracy. Lighting, moisture, minerals, preparation, camera processing, texture and selection influence results. Swatches are approximate display colours.

## Experimental frozen model

| Aspect | Description |
| --- | --- |
| Basic | Raw Lab, log-target ridge with polynomial features |
| Enhanced | Raw Lab plus supported texture indicators; unsupported/missing texture routes to basic |
| Target | Lab SOC, dry-soil mass percent |
| SOM | Conventionally derived SOC × 1.724, not an independent SOM prediction; impossible conversions withheld/null |
| Training/calibration | Group-aware 75/25 proper-training/calibration split, seed 42, nested group-aware tuning; enhanced restricted to complete 507-sample descriptor cohort |
| Uncertainty | Basic nominal 90% absolute residual; enhanced nominal 90% prediction-scaled; 95% upper-heavy research interval separately calibrated |
| Applicability | Global and pooled same-texture neighbour distance thresholds; warnings for unusual colour/limited support |
| Inference | Raw uncorrected Lab, opt-in API, no per-request fitting; invalid or ineligible input withheld |
| Artifact | Trusted transparent JSON pinned to release ID, reference digest and artifact hashes; contains private training-derived vectors |

See [model packaging](service-phase4d-packaging.md), [descriptor uncertainty](service-phase4c-descriptor-uncertainty.md), [API integration](service-phase4d-api.md). The software release does not distribute these artifacts. Exact model identity is deployment-specific and returned in model metadata. The 1.724 conversion assumes a fixed carbon fraction and does not include conversion uncertainty.

## Evidence and limits

Earlier [Phase 4B results](service-phase4b-results.md) report 256 raw eligible and 221 paired samples, with all-raw log-polynomial ridge MAE 1.767 percentage points and R² 0.270. These are historical exploratory estimates on a previously examined cohort, not performance of the final frozen model or an independent geographic holdout. High-carbon errors were large. Later expanded, descriptor and uncertainty experiments and the [scientific report generator](service-phase4c-scientific-report.md) document methodology; final metrics depend on private aggregate reports not supplied in the public tree.

Nominal interval coverage relies on assumptions such as exchangeability; no conditional, geographic, routed-mode or per-texture coverage guarantee. The upper-heavy 95% interval packaging choice is not independently validated on the final basic cohort. Do not claim generalization, calibrated absolute colour accuracy or improvement solely because CI passes. Independent spatial/device/capture-protocol validation and data/reference rights review remain necessary.

## Reproducibility and responsible disclosure

Record source tag/commit, model release ID, both artifact hashes, reference digest, input provenance, ROI/grey settings, units, validation report version, dependency lock and environment. Preserve aggregate evidence separately from identifiers, raw images and training-derived files. Only share outputs after authorization. [Third-party data](THIRD_PARTY_DATA.md) and [operations](OPERATIONS.md) describe release and use restrictions.
