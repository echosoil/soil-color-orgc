# Phase 4C.4b — recover oversized trusted legacy images

Previous run: 529 reviewed, 472 usable raw, 409 paired, 57 legacy images over 8 MiB. Keep previous evidence unchanged. This offline workflow retains original source files and review provenance. No public request limit changes: 8 MiB, 20 MP, 10000 pixels per dimension. Private bounded decode: 64 MiB, 60 MP, 16000 pixels per dimension, same single-frame format, ICC, EXIF and transparency checks as service. Use only trusted local files. Converts to sRGB, portrait orientation and existing INTER_AREA 800-pixel downscale, lossless PNG without source metadata; service decodes and analyzes the resulting derivative normally.

Run after reviewing/merging PR, from clean tracked checkout:

    RESOLVED="$(ls -dt outputs/validation/expanded-resolved-* | head -n 1)"
    OUT="outputs/validation/expanded-recovered-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/recover_oversized_soilvision_images.py \
      --manifest "$RESOLVED/manifest_reviewed.local.csv" \
      --resolution-dir "$RESOLVED" --reference data/munsell/rit_munsell.csv \
      --ack-trusted-local-images-and-reviewed-manifest yes --out "$OUT"

Control gate: at least ten directly eligible legacy photographs, every eligible control compared before recovery, identical warnings and Munsell label, CIEDE2000 <= 1.0 and raw eligibility retained. Conservative engineering fidelity threshold, not a validated soil-science acceptance standard. Errors in controls fail closed. No target-dependent selection. If gate fails, summary and private diagnostics only, no feature cache. If passes, preprocess only oversized legacy photos, re-extract full reviewed cohort with same service engine. Record complete original hashes (also check duplicate originals), derivative hashes, dimensions and decoding. Rejected originals may remain excluded. New private cache can be compared using existing script:

    MODELS="outputs/validation/recovered-models-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/compare_soilvision_models.py \
      --features "$OUT/paired-features.local.json" --commit "$(git rev-parse HEAD)" --out "$MODELS"

Retain previous summary and compare on common samples/folds before attributing any improvement to recovery. No fitted model release; sample-level exploratory CV does not establish site/camera generalization. Classification postponed. Carbon prediction remains disabled in API; original Munsell/lightness heuristics are not laboratory-trained regressors.
