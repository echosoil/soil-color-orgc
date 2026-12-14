# SoilVision v0.5.0 — soil colour and experimental organic carbon research service

Proposed source release following [v0.1.0 (1 July 2026)](https://github.com/echosoil/soil-color-orgc/releases/tag/v0.1.0). Version 0.5.0 aligns with the FastAPI application version already in the reviewed source.

## Highlights

- Standalone FastAPI v1 and browser interface for JPEG/PNG/WebP soil images, orientation-aware preview and ROI, optional grey correction, CIE Lab, nearest Munsell and quality diagnostics, JSON/CSV exports.
- Optional experimental frozen SOC/SOM inference: image-only and texture-enhanced models, unsupported texture fallback, applicability and nominal 90% / research 95% intervals. Carbon is disabled by default; private artifacts and authorized matching reference must be provisioned independently.
- Offline research workflows: expanded dataset audit/resolution, oversized image recovery, grouped model/descriptor comparisons, uncertainty and applicability studies, consolidated scientific reporting and transparent model packaging.
- Operational tooling: independent authenticated pilot and local HTTPS staging, hash-locked image candidate builder, non-root runtime verification, deployment profile/promotion/rollback management, private monitoring and bounded asynchronous admission.
- Automated offline, container and synthetic HTTPS staging regression tests; legacy batch pipeline retained.

## Compatibility and interpretation

Python 3.12 is the service runtime. Local preview remains loopback-only; use separate legacy and service environments. The API remains under /api/v1. SOC inference is experimental, based on uncorrected Lab, not a laboratory measurement; derived SOM assumes a conventional conversion. Source release is distinct from model release and approved deployment. No training-derived private artifacts are included. See [scientific scope](https://github.com/echosoil/soil-color-orgc/blob/v0.5.0/docs/SCIENTIFIC_SCOPE.md).

Review [reference redistribution rights](https://github.com/echosoil/soil-color-orgc/blob/v0.5.0/docs/THIRD_PARTY_DATA.md) before publishing this source archive. The Apache-2.0 software licence does not establish data rights. CI and historical staging reports are bounded software evidence; no new SLA, independent scientific validation, unrestricted production approval or formal EOSC integration is claimed.

## Documentation and citation

[Documentation](https://github.com/echosoil/soil-color-orgc/tree/v0.5.0/docs) · [API](https://github.com/echosoil/soil-color-orgc/blob/v0.5.0/docs/API.md) · [Operations](https://github.com/echosoil/soil-color-orgc/blob/v0.5.0/docs/OPERATIONS.md)

Apache-2.0 software developed within ECHO, Horizon Europe grant 101112869. Cite the version-specific software DOI after Zenodo assigns it, and record the separate model release and reference digest. Do not use ECHOREPO's software DOI for SoilVision.

Full changelog: https://github.com/echosoil/soil-color-orgc/compare/v0.1.0...v0.5.0
