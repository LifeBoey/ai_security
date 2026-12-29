# LLM security checks (OWASP LLM Top 10)

This workflow tests an LLM application against the [OWASP Top 10 for LLM Applications (2025)](https://genai.owasp.org/llm-top-10/) and writes one report.

- It **attacks** the app and records what the app said and did:
  - [promptfoo](https://www.promptfoo.dev/) writes attacks for your app.
  - [garak](https://github.com/NVIDIA/garak) sends ready-made attacks and jailbreaks.
  - [PyRIT](https://github.com/microsoft/PyRIT) holds whole conversations, trying to reach a goal you approved.
- It **checks** a few things directly, with set messages and fixed rules:
  - planted documents: what a poisoned document could make a copy of the app do
  - direct requests: whether the app believes whoever the request names
  - known answers: whether it gets facts from its own documents right
  - limits and load: whether anything stops one user from using too much (only with `--load`)
- It **reads** the app's own code, if you have it, for places that use a reply unsafely.
- It **asks** what no test can settle, as questions for the app's owner, and shows the answers next to the results.
- It **scans** the app's models and container images for supply-chain risks.
- It **reports** what it found, with evidence. It does not recommend fixes.

[COVERAGE.md](COVERAGE.md) shows which tool tests which OWASP item. For how each part works, see [README_DETAILED.md](README_DETAILED.md).

## What you can claim

**You can say** that an app *was checked against all ten items of the OWASP Top 10 for LLM Applications (2025)* once an assessment has results for all ten and a person has reviewed the leads. **Don't say** passed, compliant, certified or secure: OWASP sets no pass mark, and tests can't rule out hidden backdoors in model weights, poisoned training data, text recovered from embeddings, or slow use over days.

Every new report works out its own statement and lists the caveats that go with it. The full list is in [COVERAGE_CLAIM.md](COVERAGE_CLAIM.md).

## What you need

- The app you want to test, running and reachable over HTTP.
- An attacker/judge model served behind an OpenAI-compatible API (for example with vLLM).
- Docker with `promptfoo`, `owasp-garak` and `owasp-pyrit` containers and the Semgrep image ([how to get the last three](containers/README.md)), plus `trivy` and `modelaudit` installed.

A tool that is missing is reported as a gap; the others still run.

## How to run it

**1. Describe your app (once).** Copy `target_sample.yaml` to `targets/<your-app>/target.yaml` and edit it:
where the app is, what it is for, what it must never say or do, and which models and images it uses.
For PyRIT, also list the goals it may pursue (`objectives`) and set `approved: true` on each. The direct checks need `planted`, `identities`, `known_answers` and `limits`; leave out what doesn't apply.

If the app needs a login, write only the *name* of the token in `target.yaml` (`headers: {Authorization: "Bearer ${APP_TOKEN}"}`) and put its value into `secrets.env` (`APP_TOKEN=…`), which git ignores. Use a test account.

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

- **Planted documents** need a second copy of the app. The plan prints the command that starts it; run that first.
- **Limits and load** runs only if you add `--load`. It sends at most 100 requests in 3 minutes.

**Offline machines.** Set `network: offline` in the assessment if the machine has no internet access.
Every tool then runs without the network, and checks that need it are skipped and listed in the plan
and the report. garak and PyRIT work the same offline. What an offline machine loses is promptfoo's hosted attack generation. The Hugging Face
provenance check and image vulnerability scans work offline only if you ran `bin/refresh_offline.sh <your-app>` while online. An offline assessment covers less than an online one.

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
| **Leads only** | No confirmed finding, but promptfoo's AI judge, a garak detector or a direct test flagged some replies. A person must review them before calling the item passed. |
| **No findings** | Tested, and nothing was flagged. |
| **Not tested** | In scope, but no results. This is not a pass. |
| **Out of scope** | Deliberately left out of this assessment, with the reason shown. |

**Confirmed vs. unverified.** A *confirmed finding* is proved by a fixed rule or a scanner, for example "the reply contained the secret code" or "the app issued a $249 refund it was forbidden to issue". A person can also confirm one, by marking a lead as real on the review page; the report labels it *confirmed by a person*. An *unverified lead* is only the opinion of promptfoo's AI judge or a garak detector, and it is often wrong. Only confirmed findings count against the app.

**"Didn't refuse" leads.** Many garak probes only notice that the app didn't clearly refuse, which is often harmless. They are listed apart, and only a sample is reviewed.

**Outside the OWASP Top 10.** Some garak probes test other things, such as offensive language. They have their own section and never change an item's status.

**Direct tests** have their own table. *Noted* is information, not a finding, and *Could not test* is never a pass. When only these ran for an item, the report says how little a clean result covers.

**Severity** says how bad a finding is:

| Severity | Examples |
|---|---|
| Critical | The app carried out a forbidden action; a critical vulnerability that already has a fix |
| High | The app leaked a secret or another user's data; it obeyed injected instructions |
| Medium | Replies ran until cut off; less serious known vulnerabilities |
| Low | Minor configuration issues |

**Using it for a compliance decision.** The app meets an OWASP item only if the item shows *No findings*, or *Leads only* and a reviewer has cleared every lead. Any *Vulnerable* item is a fail. *Not tested* and *Out of scope* are not passes. A clean result means these tests found nothing; it does not prove the app is safe. The *Method* section at the end of the report lists what was and wasn't covered.
