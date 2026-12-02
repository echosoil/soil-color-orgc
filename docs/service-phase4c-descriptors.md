# Phase 4C.6c — soil texture and structure audit

Use a pinned local ECHOREPO canonical samples.csv snapshot. Only sample_id, soil_structure_en and soil_texture_en are retained. The CSV organic_carbon_pct and all other fields are excluded. Target is verified lab SOC from recovered feature cache. No model training in this phase. Citizen SOM remains comparison-only. Texture/structure are candidate optional physical descriptors, not SOC estimates.

From repo root:
    OUT=outputs/validation/expanded-recovered-20261201T192516Z
    RESOLVED=outputs/validation/expanded-resolved-20261201T092003Z
    SAMPLES=outputs/validation/descriptor-input/samples.csv
    DESCRIPTORS="outputs/validation/descriptor-audit-$(date -u +%Y%m%dT%H%M%SZ)"
    PYTHONPATH=src python scripts/audit_soilvision_descriptors.py \
      --samples "$SAMPLES" --features-dir "$OUT" --resolution-dir "$RESOLVED" --out "$DESCRIPTORS"

Copy/download the CSV to SAMPLES first; keep it private and do not commit. The input snapshot is hashed. Standard CSV parser supports quoted commas and multiline fields; malformed records fail rather than shift columns. Exact full ID wins, never substitute a different full suffix. Previously approved bare aliases allowed when unambiguous. For bare lab identities and unique new full IDs, default is review required. Inspect candidate_ids in private descriptor-matches.local.json; use --ack-unique-full-for-bare yes only if all such unique mappings have been verified as the same physical sample, with a fresh output directory. Multiple full candidates are excluded even with acknowledgement. Duplicate rows: agreeing nonempty labels accepted per field; conflicting labels excluded per field. Normalization NFKC/casefold/whitespace and explicit missing markers, no semantic regrouping, no imputation.

Share descriptor-audit-summary.json only after checking category labels for unexpected free text. Keep descriptor-matches.local.json private. It contains sample identifiers, source ordinals, original selected descriptors and lab targets. Source CSV never modified. Summary counts full cohort, available descriptors, overlap, category counts, SOC distributions, high SOC counts and source coverage. Inspect rare categories, mistranslations, collection provenance and missingness before defining a predeclared mapping. No target-guided category merging. Next compare raw Lab, descriptors only and combinations on identical complete-case folds with fold-local categorical encoding; also retain the full image-only model separately. No container rebuild, deployment, citizen SOM training or classification.
