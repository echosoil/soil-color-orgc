# SoilVision — repository review

Source baseline: [d8596a0](https://github.com/echosoil/soil-color-orgc/tree/d8596a0542efae6968877dcdcb18833229ac1776), reviewed 14 December 2026. Previous release v0.1.0; 66 commits ahead, 141 changed files at review. Candidate v0.5.0 matches API application version. Main is the integration branch. This is a source review, not new execution or deployment evidence.

| Area | Source |
| --- | --- |
| Legacy batch | [pipeline](src/soil_color_orgc/pipeline.py), [run_all](scripts/run_all.py), [legacy guide](docs/legacy-cli.md) |
| Colour engine | [analysis](src/soil_color_orgc/analysis.py), [image processing](src/soil_color_orgc/image_processing.py), [grey calibration](src/soil_color_orgc/gray_calibration.py), [Munsell](src/soil_color_orgc/munsell.py) |
| Web/API | [FastAPI](src/soil_color_orgc/service_api.py), [browser assets](src/soil_color_orgc/web/), [API guide](docs/API.md) |
| Research | [validation](src/soil_color_orgc/validation.py), [descriptor models](src/soil_color_orgc/descriptor_comparison.py), [uncertainty](src/soil_color_orgc/descriptor_uncertainty.py), [report](src/soil_color_orgc/scientific_report.py) |
| Frozen inference | [frozen SOC](src/soil_color_orgc/frozen_soc.py), [service adapter](src/soil_color_orgc/service_carbon.py), [package tool](scripts/package_soilvision_soc.py) |
| Operations | [admission](src/soil_color_orgc/service_admission.py), [ops](src/soil_color_orgc/service_ops.py), [deployment manager](scripts/manage_soilvision_deployment.py), [collector](scripts/collect_soilvision_metrics.py) |
| Packaging | [preview Dockerfile](Dockerfile.service), [locked Dockerfile](Dockerfile.release), [release builder](scripts/build_soilvision_release.py) |
| Validation | [tests](tests/), [CI](.github/workflows/analysis-tests.yml), [staging runner](scripts/validate_soilvision_staging.py) |

~~~mermaid
flowchart LR
    Client[Browser or API client] --> Edge[Local preview or authorized proxy]
    Edge --> API[FastAPI and bounded admission]
    API --> Decode[Decode, orient, select ROI]
    Decode --> Colour[Lab and Munsell characterization]
    Ref[Authorized reference CSV] --> Colour
    Decode --> Raw[Uncorrected Lab]
    Raw --> SOC[Optional frozen SOC/SOM]
    Models[Private pinned JSON models] --> SOC
    Colour --> Result[JSON and client CSV]
    SOC --> Result
    API --> Ops[Private aggregate metrics]
    Offline[Authorized lab/images offline] --> Training[Validation and packaging]
    Training --> Models
~~~

No ECHOREPO database dependency for local analysis. Offline training and artifact packaging are separate from inference and require authorized input. The public source tree contains a Munsell reference file whose redistribution terms are an explicit release gate. The service is not an independently validated lab substitute.

Latest observed CI on the review baseline: [push run](https://github.com/echosoil/soil-color-orgc/actions/runs/48761602022) succeeded, not a fresh run of the documentation PR. Historical operational results and limitations are preserved in phase documents. Formal EOSC acceptance, independent validation, reference/model rights and public capacity/security remain separate gates.

Start with [docs index](docs/README.md). For generated inventory use `python scripts/create_repo_overview.py` (writes REPO_INVENTORY.md, not this curated review); inspect generated output before sharing.
