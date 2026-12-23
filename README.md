# SoilVision — soil colour and experimental organic carbon analysis

[![Release](https://img.shields.io/github/v/release/echosoil/soil-color-orgc)](https://github.com/echosoil/soil-color-orgc/releases/latest)
[![Licence](https://img.shields.io/github/license/echosoil/soil-color-orgc)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Offline CI](https://github.com/echosoil/soil-color-orgc/actions/workflows/analysis-tests.yml/badge.svg?branch=main)](https://github.com/echosoil/soil-color-orgc/actions/workflows/analysis-tests.yml)
[![Horizon Europe](https://img.shields.io/badge/Horizon%20Europe-101112869-003399)](https://cordis.europa.eu/project/id/101112869)

**[ECHO project](https://echosoil.eu)** · [Documentation](docs/README.md) · [API guide](docs/API.md) · [Scientific scope](docs/SCIENTIFIC_SCOPE.md) · [Repository review](REPO_OVERVIEW.md) · [Releases](https://github.com/echosoil/soil-color-orgc/releases)

SoilVision is an independent research service and offline analysis toolkit developed for ECHO soil citizen science. It characterizes soil colour from photographs, provides CIE Lab and nearest Munsell matches, and optionally estimates soil organic carbon (SOC) and derived soil organic matter (SOM) using operator-provisioned experimental models.

**Research use only.** Colour is not a chemical assay. SOC/SOM estimates are not validated substitutes for laboratory measurements or suitable as the sole basis for regulatory, agronomic or carbon-credit decisions. The software is open source; access to any hosted pilot, reference data and frozen models is governed separately.

## What is included

- Browser interface with image preview, interactive or numeric soil and grey-reference ROI selection, colour diagnostics, approximate swatches, JSON/CSV result downloads.
- FastAPI v1 API for JPEG, PNG and WebP image analysis and previews, model metadata and health.
- Optional frozen image-only and texture-enhanced SOC inference, uncertainty intervals and applicability warnings. Colour-only works without private model files. The legacy heuristic is not used as API fallback.
- Offline feature extraction, data matching, grouped model comparison, descriptor audits, uncertainty analysis and scientific reporting.
- Docker local preview, authenticated restricted pilot and isolated HTTPS staging; locked image candidate builder, deployment profiles, private metrics and bounded admission.
- Original batch research workflow, retained in [legacy CLI guide](docs/legacy-cli.md).

## Quick start — local colour-only preview

**Upgrading an existing pilot?** Read the [reference migration and pilot promotion instructions](docs/pilot-promotion.md) before updating.

Python 3.12 is the tested service runtime. Docker Compose or a separate Python environment is sufficient. No ECHOREPO account or database is required locally. Supply a reference CSV that you are authorized to use. The Apache software licence does not establish Munsell data rights. See [third-party data](docs/THIRD_PARTY_DATA.md).

~~~bash
git clone https://github.com/echosoil/soil-color-orgc.git
cd soil-color-orgc
# Synthetic reference for functional smoke testing only, not a colour standard:
REF="$(mktemp)"
printf 'h,V,C,X_D65,Y_D65,Z_D65\n10YR,3,4,0.15,0.14,0.07\n' > "$REF"
chmod 644 "$REF"
export SOIL_COLOUR_REFERENCE="$REF"
docker compose -p soilvision-preview -f docker-compose.service.yml up -d --build
~~~

Open http://127.0.0.1:8086/ and check http://127.0.0.1:8086/health. Use an authorized real reference for meaningful colour matching. The file must be readable by container UID 10001. This preview is unauthenticated and must stay on loopback; use SSH forwarding on a remote host. If port 8086 is occupied, set SOIL_COLOUR_PORT to a free local port, not the existing pilot port.

~~~bash
docker compose -p soilvision-preview -f docker-compose.service.yml down
rm -- "$REF"
~~~

Alternatively, in a clean Python 3.12 environment:

~~~bash
python3.12 -m venv .venv-service
source .venv-service/bin/activate
python -m pip install -r requirements-api.txt
export SOIL_COLOUR_REFERENCE=/absolute/path/to/approved-reference.csv
PYTHONPATH=src python -m uvicorn soil_color_orgc.service_api:app --host 127.0.0.1 --port 8086 --workers 1 --no-access-log
~~~

Use the browser or the [API guide](docs/API.md); OpenAPI is available at /docs and /openapi.json subject to deployment policy. Do not mix the legacy GUI OpenCV environment with headless service dependencies.

## Optional experimental carbon model

Disabled by default in service configuration. The public source archive does not supply the approved frozen artifacts. Operators must provision exact trusted basic/enhanced JSON files and matching reference, pin their hashes and model release ID, and approve usage rights. See [packaging](docs/service-phase4d-packaging.md), [API integration](docs/service-phase4d-api.md) and [scientific scope](docs/SCIENTIFIC_SCOPE.md). Never commit or distribute private training-derived vectors, photographs or lab results.

## Tests and deployment

~~~bash
python3.12 -m venv .venv-validation
source .venv-validation/bin/activate
python -m pip install -r requirements-validation.txt pytest httpx
PYTHONPATH=src python -m pytest -q tests
~~~

[CI](.github/workflows/analysis-tests.yml) runs offline tests, an isolated container smoke and local authenticated HTTPS browser staging with synthetic inputs. These tests demonstrate software behaviour, not scientific accuracy or external service acceptance.

For a real restricted pilot, see [operations](docs/OPERATIONS.md), [locked candidate builds](docs/service-phase5c-release.md) and [release instructions](docs/RELEASING.md). Do not expose a preview port publicly or benchmark a live pilot. Source releases, model releases, deployment approval and EOSC onboarding are independent.

## Citation, licence and funding

See [CITATION.cff](CITATION.cff). Cite the exact software release or its version-specific Zenodo DOI when assigned; identify the model release and reference digest separately for reproducibility. No DOI is assumed until Zenodo confirms it.

Software is licensed under [Apache-2.0](LICENSE), subject to separate rights for third-party data. Developed within ECHO (Engaging Citizens in soil science: the road to Healthier sOils), funded by the European Union under Horizon Europe grant agreement [101112869](https://cordis.europa.eu/project/id/101112869). [EOSC readiness](docs/eosc-readiness.md) documents preparation and open gates, not formal integration.
