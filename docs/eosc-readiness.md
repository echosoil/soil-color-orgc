# SoilVision — EOSC service readiness

Objective: independently usable experimental soil colour and SOC/SOM research service, portable to an approved Node. Initial proposed hosting is Quanta-managed infrastructure; confirm route with the EOSC onboarding team and ECHO consortium. Service acceptance, not local deployment or catalogue submission alone, is the proposed RO4-4 counting milestone. Basic and enhanced are modes of one service. No formal acceptance or KPI increment is claimed.

Official entry points (requirements and route must be confirmed before acceptance):
- https://open-science-cloud.ec.europa.eu/support/resources-and-services-onboarding-policy
- https://open-science-cloud.ec.europa.eu/support/documentation
- https://open-science-cloud.ec.europa.eu/news/eosc-eu-node-introduces-new-enhancements-users-and-contributors

This is an engineering checklist, not a certified policy compliance assessment. Direct EU Node requirements, thematic route, exact capacity and AAI/monitoring/helpdesk interfaces must be agreed with onboarding team. Do not infer formal requirements from this checklist.

| Area | State | Next evidence / gate |
| --- | --- | --- |
| Scientific functionality | Exploratory report and frozen artifacts completed | Preserve exact release, limitations; independent external validation separate |
| API and documentation | SOC adapter merged in PR #20; operator reported working staging inference | Retain automated SOC-enabled acceptance evidence |
| Web interface | PR #21 merged; GitHub CI passed; operator staging browser checks returned TargetClosedError | Local Chromium diagnostic and repeat SOC-enabled browser checks; manual accessibility review |
| Container portability | Corrected locked candidate built and locally validated (PR #24) | Operator-reviewed promotion/rollback via PR #25; OS/base scan remains open |
| Security and capacity | Operator report: 19 checks passed, 2 external gates not run; 0 Python advisory findings; 2.02 s recovery | PR #27 bounded asynchronous admission proposed; verify small/large workloads; sustained authenticated capacity, worker hard deadlines, OS/base/Nginx scans and external access remain open |
| Authentication/authorization | Basic auth pilot only | Deferred until registration and actual Node requirements |
| Monitoring and support | PR #26 private Prometheus exposition and operator-side textfile collector proposed | Validate collection, integrate existing private monitoring, review alerts and support ownership |
| Service metadata and policies | Incomplete | Future service description, legal owner, privacy, terms, support, sustainability, operational commitments |
| Data and third-party rights | Pending formal review | Reference rights, model/training-derived data permission and upload handling; do not assume software licence covers data |
| Formal onboarding | Pending | Confirm Contributor eligibility, Node route, submission, technical assessment and production acceptance |
| KPI evidence | Not countable yet | Confirm thematic Node counting with consortium and retain formal acceptance evidence |

PR numbers provisional. Administrative work should proceed in parallel. Do not expand regression exploration before completing operational release work unless an actual blocker is found. Independent scientific validation remains necessary before claiming quantitative generalization, and intended experimental use must be agreed with service owner and onboarding team.
