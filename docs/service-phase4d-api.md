# Phase 4D.2 — opt-in frozen SOC inference

The v1 image API remains backward compatible. POST /api/v1/analyze?carbon=true&texture=sandy (raw image bytes, Content-Type image/jpeg, image/png or image/webp). Without carbon=true the response is unchanged; carbon_proxy remains null and never activates the legacy heuristic. With opt-in, carbon.status is experimental, withheld, unavailable or disabled. Experimental output contains release ID, model mode, SOC, conventional derived SOM, standard_90 and research_95_upper intervals, applicability and warnings. Values are dry-soil mass percent. Unknown or low-support texture falls back to basic. No lab measurement or conditional coverage guarantee. Grey correction affects colour output, not prediction: a separate uncorrected pass uses the same decoded image and soil ROI. Only eligible raw features are predicted, including no_close_munsell_match as the sole allowed warning. Nonfinite/invalid prediction is withheld. No private artifact content exposed. Query text is not retained in counters; unknown requested texture is not echoed in carbon output.

Configuration is disabled by default (SOILVISION_SOC_ENABLED=false). Enable with exact lowercase true and pin both file hashes and release ID. Both must match the running reference digest, schema and mode. Invalid config/artifacts leave colour service available, with carbon unavailable and fixed non-sensitive reason in /api/v1/models. Health checks still represent colour service readiness, not carbon readiness. Verify /api/v1/models reports experimental and expected release before approval. The existing unauthenticated pilot health remains minimal. No per-request reload or retraining. Fixed aggregate status/mode/reason counts in private /ops/metrics; no photo, Lab, sample identifier, IP or arbitrary texture in these counters.

## Restricted staging test

Use the approved real reference, not the synthetic staging CSV, because artifacts pin its digest. Obtain operator approval for reference and artifact use. Keep the existing pilot untouched. From repository root with clean checkout:

    PACKAGE="$(ls -dt outputs/validation/soc-package-* | head -n 1)"
    export SOILVISION_SOC_RELEASE_ID=soc-v1-experimental-078a63fb498fb527
    export SOILVISION_SOC_BASIC_SHA256=051ce6ef3d77126d9f466a625ef8b6cf6c5c9c8b3d8a1c0a61da751fe2df0c54
    export SOILVISION_SOC_ENHANCED_SHA256=aa7ce2025b0230f68c303955341b9729dd4396f02c1717facc060423e4255d6a
    export SOILVISION_SOC_BASIC_FILE="$(realpath "$PACKAGE/basic-soc-model.local.json")"
    export SOILVISION_SOC_ENHANCED_FILE="$(realpath "$PACKAGE/enhanced-soc-model.local.json")"
    sha256sum "$SOILVISION_SOC_BASIC_FILE" "$SOILVISION_SOC_ENHANCED_FILE"
    export SOIL_COLOUR_REFERENCE="$PWD/data/munsell/rit_munsell.csv"
    export SOILVISION_STAGING_DIR="$HOME/.soilvision-staging"
    export SOILVISION_IMAGE="soilvision:staging-$(git rev-parse --short=12 HEAD)"
    docker build -f Dockerfile.service -t "$SOILVISION_IMAGE" .
    docker compose -p soilvision-staging -f docker-compose.staging.yml -f docker-compose.soc.yml up -d --wait

Use exact reviewed package if newest differs; compare digest against pins. Private model paths must be readable by container UID 10001, not publicly readable on host. Ask administrator for ACL if necessary (for rootful Docker without user namespace mapping, e.g. setfacl -m u:10001:r -- "$SOILVISION_SOC_BASIC_FILE" "$SOILVISION_SOC_ENHANCED_FILE"). Do not change directory permissions or commit artifacts. Docker build context excludes data and outputs. Existing staging TLS credentials must be valid; initialize a fresh staging state if necessary per service-phase5b-staging.md. Overlay mounts only two files read-only, not the whole package.

    curl --cacert "$SOILVISION_STAGING_DIR/ca.crt" --user staging https://127.0.0.1:8443/api/v1/models
    curl --cacert "$SOILVISION_STAGING_DIR/ca.crt" --user staging \
      -H 'Content-Type: image/png' --data-binary @authorized-soil.png \
      'https://127.0.0.1:8443/api/v1/analyze?carbon=true&texture=sandy'

Curl prompts for password. Match Content-Type to actual file. Check basic without texture, enhanced with sandy, basic with other (low support), unknown texture fallback, carbon omitted without opt-in, invalid or white image and grey mode. Keep image and result local; share aggregate smoke status only. The previous staging validation runner assumes disabled carbon, so run it in colour-only configuration; full updated release acceptance is a later phase. To revert staging, recreate with base compose only (without overlay). No changes to public pilot, UI, authentication, rate limits or live proxy. Do not count as formal EOSC integration.
