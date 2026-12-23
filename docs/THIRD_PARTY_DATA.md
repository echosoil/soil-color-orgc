# Third-party data and release gate

The repository LICENSE is Apache-2.0 for software. It does not establish rights to redistribute third-party colour references, participant images, laboratory datasets, training-derived artifacts or generated reports.

The former tracked data/munsell/rit_munsell.csv is excluded from new checkouts. Supply an authorised reference outside Git. See [migration](pilot-promotion.md). Existing phase documentation explicitly requires verification of RIT reference provenance and redistribution/service-use rights. GitHub and Zenodo automatically archive tracked source files, including this CSV, regardless of .dockerignore. Its presence in an older public release is not proof of permission.

**Before tagging/publishing:** record the authoritative source, applicable licence/terms, attribution, and permission to redistribute that exact file and use it in the service. If redistribution is not authorized or cannot be confirmed, do not release a tree containing it; prepare a separate reviewed change to remove the tracked CSV, ignore it, update affected example paths and require a user-supplied authorized reference. Assess prior public copies separately with the owner. Never rewrite a published tag to conceal the issue.

The local preview can use a synthetic one-row reference as in the main README and CI, but that is not a scientifically meaningful standard. Production operators must separately approve reference usage and keep actual provenance/digests.

Frozen SOC packages contain individual training-derived reference vectors and are private even without sample IDs. Do not attach model JSON, participant images, lab data, private validation reports, deployment profiles, credentials, wheelhouses or local state to a GitHub/Zenodo source release. Audit the final archive inventory and actual tracked content. No model or dataset licence is implied by software publication.
