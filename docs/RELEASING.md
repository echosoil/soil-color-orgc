# Releasing SoilVision source code

Candidate v0.5.0, matching the existing FastAPI version. Previous published release v0.1.0 (2026-07-01). Default/integration branch is main; there is no develop branch in the reviewed repository. Do not create a release from an unmerged feature branch. Source release is not a model release, Docker deployment, dataset deposition or EOSC registration.

## Pre-publication checklist

- [ ] Review and merge documentation PR into main; confirm version, release notes, citation authorship, Apache-2.0 and funding.
- [ ] **Resolve tracked Munsell CSV redistribution rights** per [THIRD_PARTY_DATA.md](THIRD_PARTY_DATA.md). If not confirmed, remove from candidate tree in a separately reviewed change and update examples. Do not publish a new GitHub/Zenodo source archive containing unapproved material.
- [ ] Inspect tracked files and final git archive: no credentials, private paths/state, participant data, model JSON or unapproved third-party assets. Review any attribution requirements.
- [ ] Run offline tests and all CI jobs on final main revision. Verify actual logs and artifacts; historical CI is not evidence for the new commit. Review known issues.
- [ ] For an operational claim or deployment, build exact locked candidate, run approved staging tests with disabled/enabled model, browser and operational assessment, audit dependencies and OS/base/proxy, verify rights and rollback; otherwise keep release source-only and limitations explicit.
- [ ] Verify Zenodo integration is enabled for this specific repository before publication. No ECHOREPO DOI reuse.

## Verify the candidate

Run in a clean non-production checkout:

~~~bash
git fetch origin --tags
git switch main
git pull --ff-only origin main
git status --short
git log --oneline v0.1.0..HEAD
git diff --stat v0.1.0..HEAD
git ls-files
git archive --format=tar HEAD | tar -tf -
python3.12 -m venv .venv-validation
source .venv-validation/bin/activate
python -m pip install -r requirements-validation.txt pytest httpx
PYTHONPATH=src python -m pytest -q tests
~~~

For local service smoke use [README](../README.md). CI [analysis-tests.yml](../.github/workflows/analysis-tests.yml) includes offline tests, Docker smoke and local HTTPS staging. Capture final SHA, CI run URL and reviewed archive/rights evidence privately. If the branch changes, recheck final candidate. Confirm clean tracked checkout and matching remote commit.

## Create tag and draft

Only after all applicable gates, with clean reviewed main:

~~~bash
git fetch origin --tags
git rev-parse HEAD
git rev-parse origin/main
git tag -l v0.5.0
git ls-remote --tags origin refs/tags/v0.5.0
~~~

SHA values must match; both tag queries must be empty. Stop if tag already exists; do not retarget a published tag.

~~~bash
git tag -a v0.5.0 -m "SoilVision v0.5.0"
git push origin refs/tags/v0.5.0
gh release create v0.5.0 --repo echosoil/soil-color-orgc \
  --verify-tag --draft \
  --title "SoilVision v0.5.0 — soil colour and experimental organic carbon research service" \
  --notes-file RELEASE_NOTES_v0.5.0.md
~~~

Alternatively create draft in [GitHub Releases](https://github.com/echosoil/soil-color-orgc/releases/new) with existing tag, title and prepared notes. No binary/model/data attachment needed. GitHub generates ZIP/tar.gz. Review source contents and mark latest stable source release if approved (scientific predictions remain experimental); use prerelease designation if release itself is provisional. Publish only after rights and checks.

## Zenodo

Enable [GitHub integration](https://zenodo.org/account/settings/github/) for soil-color-orgc, not echorepo-lite. After publishing, verify software deposition in the same version series as any previous SoilVision record; check source archive, creator, title, version, Apache-2.0, grant and separate data rights. If Zenodo creates a draft, review and publish it once; do not create duplicates. Verify actual version and concept DOIs. Add version DOI to GitHub release description and concept DOI to README as native Zenodo badge in a later documentation PR. Never invent DOI or retag to insert it.

## Deployment

Optional and separately authorized. Follow [operations](OPERATIONS.md), [locked candidate](service-phase5c-release.md) and [deployment management](service-phase5e-deployment.md). Preserve previous image/model/config and rollback; no production commands are required for source publication.
