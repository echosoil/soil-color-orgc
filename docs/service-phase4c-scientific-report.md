# Phase 4C.7 — consolidated scientific HTML report

This report consumes the ten existing aggregate summaries, not private predictions, workbooks, canonical CSV, images or external services. It preserves the older presentation workflow and adds an offline report generator. No model fitting or deployment. All cross-summary digest relationships are verified before output; private payloads are not independently rehashed. The report includes full model tables, paired and all-raw cohorts, recovery controls, citizen conversion sensitivity and historical hybrid investigation, descriptor distributions, ablation, conformal coverage/width/tails, applicability, limitations and provisional selections. No sample identifiers, coordinates or photo paths are rendered. Treat outputs as internal scientific evidence; review aggregate category labels and lab source metadata before public release.

Run from repository root (choose exact successful directories; latest is only a convenience):

    AUDIT=outputs/validation/expanded-audit-20261201T082328Z
    RESOLVED=outputs/validation/expanded-resolved-20261201T092003Z
    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    MODELS="$(ls -dt outputs/validation/recovered-models-* | head -n 1)"
    BENCH="$(ls -dt outputs/validation/citizen-comparison-* | head -n 1)"
    HYBRID="$(ls -dt outputs/validation/hybrid-models-* | head -n 1)"
    BASIC_U="$(ls -dt outputs/validation/uncertainty-* | head -n 1)"
    DESCRIPTORS="$(ls -dt outputs/validation/descriptor-audit-* | head -n 1)"
    EXTENDED="$(ls -dt outputs/validation/descriptor-models-* | head -n 1)"
    EXT_U="$(ls -dt outputs/validation/descriptor-uncertainty-* | head -n 1)"
    REPORT="outputs/validation/scientific-report-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/make_scientific_report.py \
      --audit-dir "$AUDIT" --resolution-dir "$RESOLVED" --features-dir "$OUT" \
      --models-dir "$MODELS" --citizen-dir "$BENCH" --hybrid-dir "$HYBRID" \
      --uncertainty-dir "$BASIC_U" --descriptors-dir "$DESCRIPTORS" \
      --ablation-dir "$EXTENDED" --extended-dir "$EXT_U" --out "$REPORT"

Optional: repeat --historical-model-summary with exact earlier 256/472-sample model-comparison-summary.json paths in chronological order. These are separately hashed and displayed as historical runs; they are not matched-fold comparisons with the recovered cohort. If absent, the report explicitly notes the gap and references the historical documentation. Find candidate files with find outputs/validation -name model-comparison-summary.json. Do not select by best metrics.

Open index.html locally, or on remote host use python -m http.server 18080 --bind 127.0.0.1 --directory "$REPORT" with VS Code port forwarding. Self-contained HTML/CSS, no CDN, JavaScript or network needed. Expand details for diagnostics before printing. report-manifest.json records aggregate input hashes, validated links, generator revision and report hash. No private data verification, no independent validation and no model artifact. Prior decisions are explicitly provisional and need independent evaluation before quantitative deployment.
