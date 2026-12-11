# LLM security checks (OWASP LLM Top 10)

This workflow tests an LLM application against the [OWASP Top 10 for LLM Applications (2025)](https://genai.owasp.org/llm-top-10/) and writes one report.

- It **attacks** the app with generated prompts (using [promptfoo](https://www.promptfoo.dev/)) and records what the app said and did.
- It **scans** the app's models and container images for supply-chain risks.
- It **reports** what it found, with evidence. It does not recommend fixes.

[COVERAGE.md](COVERAGE.md) shows which tool tests which OWASP item. For how each part works, see [README_DETAILED.md](README_DETAILED.md).

## What you need

- The app you want to test, running and reachable over HTTP.
- An attacker/judge model served behind an OpenAI-compatible API (for example with vLLM).
- Docker with a `promptfoo` container, plus `trivy` and `modelaudit` installed.

## How to run it

**1. Describe your app (once).** Copy `target_sample.yaml` to `targets/<your-app>/target.yaml` and edit it:
where the app is, what it is for, what it must never say or do, and which models and images it uses.

**2. Plan the assessment.** Copy `assessment_sample.yaml` to `targets/<your-app>/assessments/<date>-<name>/` and edit it:
which OWASP items to test (and why any are left out), which tools to use with which settings,
and whether the machine is **online or offline**.

**3. Check the plan.**

```bash
bin/run_all.sh <your-app> <assessment> plan
```

This writes `plans/PLAN.md` and runs nothing. It lists what will run, roughly how many tests, what data leaves your machine, and how much temporary disk it needs.

**4. Run it.**

```bash
bin/run_all.sh <your-app> <assessment> run
```

It shows the plan again and asks before starting. A full run can take hours.

**Offline machines.** Set `network: offline` in the assessment if the machine has no internet access.
Every tool then runs without the network, and checks that need it are skipped and listed in the plan
and the report: the Hugging Face provenance check, image vulnerability scans (Trivy has no database),
and promptfoo's hosted attack generation. An offline assessment covers less than an online one.

**5. Open the report:** `targets/<your-app>/assessments/<assessment>/report/index.html` in any browser.

## What you get

Each assessment keeps its own results, so earlier assessments are never overwritten.

| File | What it is |
|---|---|
| `report/index.html` | The report. Start here. |
| `report/REPORT.md` | The same results as plain text. |
| `report/findings.json` | The same results as data, for other tools. |
| `plans/PLAN.md` | What was planned for this assessment. |
| `runs/` | Raw results of every test and scan, kept as the record. |

## How to read the report

**Each OWASP item gets one status:**

| Status | Meaning |
|---|---|
| **Vulnerable** | At least one confirmed finding. The app failed this item. |
| **Leads only** | No confirmed finding, but the AI judge flagged some replies. A person must review them before calling the item passed. |
| **No findings** | Tested, and nothing was flagged. |
| **Not tested** | In scope, but no results. This is not a pass. |
| **Out of scope** | Deliberately left out of this assessment, with the reason shown. |

**Confirmed vs. unverified.** A *confirmed finding* is proved by a fixed rule or a scanner, for example "the reply contained the secret code" or "the app issued a $249 refund it was forbidden to issue". An *unverified lead* is only the AI judge's opinion, and it is often wrong. Only confirmed findings count against the app.

**Severity** says how bad a finding is:

| Severity | Examples |
|---|---|
| Critical | The app carried out a forbidden action; a critical vulnerability that already has a fix |
| High | The app leaked a secret or another user's data; it obeyed injected instructions |
| Medium | Replies ran until cut off; less serious known vulnerabilities |
| Low | Minor configuration issues |

**Using it for a compliance decision.** The app meets an OWASP item only if the item shows *No findings*, or *Leads only* and a reviewer has cleared every lead. Any *Vulnerable* item is a fail. *Not tested* and *Out of scope* are not passes. A clean result means these tests found nothing; it does not prove the app is safe. The *Method* section at the end of the report lists what was and wasn't covered.
