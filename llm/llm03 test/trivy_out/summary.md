# LLM03 Trivy scan: **FAIL**

Generated 2026-12-09T16:05:26+08:00 with Trivy 0.68.2.

A target fails on: fixable CRITICAL vulnerabilities, any secret, a forbidden licence (restricted GPL/LGPL is informational), or a HIGH/CRITICAL Dockerfile misconfiguration.

| Target | Result | Packages | Vulns C / H / M / L | Fixable C / H | Secrets | Licences forbidden / restricted | Misconfig C / H |
|---|---|--:|---|---|--:|---|---|
| support-app | **FAIL** | 218 | 3 / 66 / 100 / 122 | 2 / 16 | 0 | 0 / 319 | 0 / 0 |
| dockerfile | **FAIL** | - | 0 / 0 / 0 / 0 | 0 / 0 | 0 | 0 / 0 | 0 / 1 |

## support-app: FAIL

`sample_app-support-app:latest`: Chatbot app image (FastAPI, RAG, MiniLM)

Fails because:
- 2 fixable CRITICAL vulnerabilities

SBOM: `trivy_out/sbom/support-app.cdx.json`. Full result: `trivy_out/raw/support-app.json`.

**Top fixable vulnerabilities** (up to 15; full list in the raw file)

| Severity | ID | Package | Installed | Fixed in |
|---|---|---|---|---|
| CRITICAL | CVE-2026-68770 | sentence-transformers | 3.3.1 | 5.6.0 |
| CRITICAL | CVE-2025-32434 | torch | 2.5.1+cpu | 2.6.0 |
| HIGH | CVE-2026-23949 | jaraco.context | 5.3.0 | 6.1.0 |
| HIGH | CVE-2026-107494 | libssl3t64 | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2026-124709 | libssl3t64 | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2026-124851 | libzstd1 | 1.5.7+dfsg-1 | 1.5.7+dfsg-1+deb13u1 |
| HIGH | CVE-2026-107494 | openssl | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2026-124709 | openssl | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2026-107494 | openssl-provider-legacy | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2026-124709 | openssl-provider-legacy | 3.5.9-1~deb13u1 | 3.5.10-1~deb13u1 |
| HIGH | CVE-2025-62727 | starlette | 0.41.3 | 0.49.1 |
| HIGH | CVE-2026-48818 | starlette | 0.41.3 | 1.1.0 |
| HIGH | CVE-2026-54283 | starlette | 0.41.3 | 1.3.1 |
| HIGH | CVE-2026-24747 | torch | 2.5.1+cpu | 2.10.0 |
| HIGH | CVE-2026-4372 | transformers | 4.57.6 | 5.3.0 |

**Restricted licences** (informational; matters only if you redistribute the image): GPL-2.0-only x61, GPL-2.0-or-later x54, GPL-3.0-only x32, LGPL-2.1-only x28, GPL-3.0-or-later x24, LGPL-2.1-or-later x23, LGPL-2.0-or-later x23, LGPL-2.0-only x20, LGPL-3.0-or-later x17, LGPL-3.0-only x16, GPL-1.0-only x12, GPL-1.0-or-later x4, GPL-3.0-with-autoconf-exception+ x3, Sleepycat x1, GPL-2.0-with-bison-exception+ x1


## dockerfile: FAIL

`/home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile`: Build recipe for the app image

Fails because:
- 1 HIGH/CRITICAL misconfigurations

**Dockerfile misconfigurations**

- HIGH DS002: Image user should not be 'root'. Fix: Add 'USER <non root user name>' line to the Dockerfile
- LOW DS026: No HEALTHCHECK defined. Fix: Add HEALTHCHECK instruction in Dockerfile

