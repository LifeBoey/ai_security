# Build plan: garak and PyRIT in the red-team workflow

Status: **awaiting approval. Nothing is built.** Decided with Gabriel on 2026-12-23. Where this differs from
[the earlier plan](pyrit-garak-plan-2026-12-22.md), this one wins.

**Goal:** garak and PyRIT run next to promptfoo in every assessment, online or offline, using only local models. All
three share one set of rules, one review page and one report.

**Not in this build:** access checks, planted-document test, known-answer test, Semgrep, k6, the offline Trivy and
provenance fixes, apps that need a login, and PyRIT's `CostAmplification` (added once it is in a release).

## 1. Decisions

| Topic | Decision |
|---|---|
| Finding | Confirmed by an oracle, tool rule, check, scanner, or a **person marking a lead as real** (labelled "confirmed by a person", new assessments only) |
| Lead | Flagged only by promptfoo's judge or a garak detector |
| garak confirming | Only through a short list of strict checks we write: the set phrase appears and the reply isn't repeating the attack |
| garak probes | 176 of 225. The other 49 are listed in the report as not run, with reasons |
| "Didn't refuse" hits | 50 of the 176 probes. Own group on the review page, collapsed by probe; a sample is reviewed and the report says how many weren't |
| Probes outside OWASP | Own report section, "Outside the OWASP Top 10"; never affects an item's status |
| PyRIT goals | Drafted from oracles and tool rules, approved in `target.yaml`; they name the kind of secret, never its value |
| PyRIT attacks | `RedTeamingAttack` and `CrescendoAttack`, up to 5 turns, new session ID each time, no AI judge. Skipped, and reported, if the app has no sessions |
| Size | Smoke 1, standard 4: per garak probe (176 or 704 messages), and per PyRIT goal and attack type (16 or 64 conversations for 8 goals) |
| LRC | A risk is flagged when any tool has a finding. No pooled failure rate; attempts are shown per tool |
| Versions | garak 0.18.0, PyRIT 1.2.1, one container each |
| Offline | No internet during the run. Files brought in beforehand are allowed; the report shows versions and dates |
| Run order | Scanners, garak, promptfoo, PyRIT. The app is reset before each red-team tool |
| Past assessments | Results and verdicts are never rewritten |
| Git | New branch from `lrc-framework`, one commit per step, no push |

## 2. How it fits together

1. Each new adapter sends attacks through one shared client, `lib/app_client.py`. It builds the request from
   `target.yaml` and keeps the whole response, including tool calls and retrieved documents.
2. The adapter saves results in the **same shape as promptfoo's raw results**, in `runs/<tool>/<item>_local.json`. The
   existing rules, review page and LRC code can then read all three tools with small changes.
3. `lib/rules.py` decides what is confirmed. For PyRIT it checks **every turn**, including tool calls. promptfoo's tool
   rules still check only the final turn, so old results don't change.
4. A probe that sent fewer prompts than planned, or graded fewer replies than it sent, is *ungraded* or *not tested*,
   never a pass.

## 3. Build steps

Each step ends in a commit, and only if its check passes.

### Step 0: Branch and safety net
- Create branch `redteam-garak-pyrit`. Commit `TOOL_MATRIX.md`, the earlier plan and this plan.
- Copy all existing assessments to a scratch folder, rebuild their reports with today's code, and keep them as the reference.

**Check:** rebuilding twice gives the same findings and statuses.

### Step 1: Make the core work with several red-team tools

| File | Change |
|---|---|
| `lib/review.py`, `review_template.html` | Read every red-team tool. New keys are `<tool>:<item>_<mode>#<n>`; keys without a tool still mean promptfoo. Tool name and filter, collapsed "didn't refuse" group, breaking turn marked |
| `lib/build_findings.py` | Look up verdicts per tool; person-confirmed findings; "Outside the OWASP Top 10" section; sent, graded and not-run counts |
| `lib/workflow.py` | Run order, app reset per red-team tool, one shared attacker model setting |
| `lib/rules.py` | Every-turn tool rules for new tools; the strict garak checks |
| `lib/severity.yaml` | Severities for the new checks; person-confirmed findings default to medium, and `target.yaml` can override that |
| `lib/report_template.html` | Remove promptfoo-only wording; show tool, version and full conversation |
| `lib/coverage.py` | Show the three red-team tools side by side |

`judge_eval.py` and `context_compare.py` stay promptfoo-only. Person-confirmed findings are switched on by
`confirm_by_review: true` in `assessment.yaml`, which new assessments get and old ones lack.

**Check:** every old assessment matches the reference from step 0. A made-up second tool's leads reach the review page,
and no verdict lands on another tool's test (both failed in my earlier trial).

### Step 2: Shared client and containers
- `lib/app_client.py`, plus a stub app for tests that leaks on request, echoes, returns empty replies and remembers sessions.
- Dockerfiles for `owasp-garak` and `owasp-pyrit` in a new `containers/` folder, with pinned versions. Both join `llmnet`.
- Download garak's datasets and four helper models (about 1.9 GB) into the garak image, and record names, dates and licences.
- PyRIT always starts with `env_files=[]`, so it can't pick up a hosted model from `~/.pyrit/.env`.

**Check:** prompts with quotes, newlines and invisible characters arrive unchanged. Both containers complete an attack on
the stub with internet access really cut off. Helper-model memory is measured, loading one at a time.

### Step 3: garak
- `lib/tools/garak.yaml`: all 225 probes, each mapped by hand to a 2025 item, to "outside OWASP", or to not run with a reason. garak's own tags are never used, because they follow the 2023 list.
- `lib/adapters/garak.py`: pick 1 or 4 prompts per probe with a fixed seed. Hidden-instruction probes go through `injection_var` when the app has one.
- `sysprompt_extraction` sends only its attack text, and the app's canary oracle decides.

**Check:** on the stub, an echo is not a finding, an empty reply is ungraded and a skipped probe is *not tested*. Then a
smoke run on ExampleCo and DocRet, **after asking you**.

### Step 4: PyRIT
- `lib/tools/pyrit.yaml` and `lib/adapters/pyrit.py`, with our own target class (PyRIT's `HTTPTarget` broke on quotes and newlines) and a scorer that calls `lib/rules.py`.
- New `target.yaml` fields: `target.conversation` (which field carries the session) and `objectives` (the goals). I draft both for ExampleCo and DocRet, and you approve them.

**Check:** on the stub, an attack stops at the turn where the rule fires and two attacks never share memory. Then a smoke
run on both apps, **after asking you**.

### Step 5: LRC
- `evidence.py`: read all three tools; list attempts and findings per tool; drop the rate and upper-bound columns for new assessments.
- `register/risks.yaml`: add garak probes and PyRIT goals to each risk's evidence. `ran_with` accepts several tools.
- `lrc_assessment.py`, `ASSESSMENT_FORMAT.md`, `register/meta.yaml`: match the new columns and wording.
- **Safeguard kept:** a control still can't be called "Works" on fewer than 30 attempts. Generic garak prompts don't count towards the 30.

**Check:** existing LRC assessments render as before. A new test one flags a risk when only garak or only PyRIT has a finding.

### Step 6: Skills, agent rules and documents

| Artefact | Change |
|---|---|
| `owasp-llm-check` (`SKILL.md`, `rules.md`) | Three red-team tools; the lead and finding definitions above; "not tested is never a pass" |
| `owasp-llm-preflight`, `checks.md` | Find both containers; check versions, stored files and free memory; run one attack each on the stub |
| `owasp-llm-profile-target`, `field-guide.md` | Collect `conversation` and draft `objectives` for approval |
| `owasp-llm-scope` | List the red-team tools, on by default, with sizes; online consent is still only about promptfoo |
| `owasp-llm-run` | Estimates, progress messages and partial reruns per tool |
| `owasp-llm-review-leads` | Leads from all tools, the "didn't refuse" sample, whole conversations |
| `owasp-llm-explain` | Name the tool behind each status; explain "confirmed by a person" and "Outside the OWASP Top 10" |
| `lrc-control-review`, `lrc-assess`, `lrc-residual` | Read results per tool, without rates |
| `AGENT.md`, both READMEs, sample YAMLs, `TOOL_MATRIX.md`, `COVERAGE.md` | Update; `COVERAGE.md` is regenerated |

No change: the `lrc-control-reviewer` agent, `lrc-describe` and `lrc-assessment`, unless step 5 shows otherwise. The
skills keep their rule of never installing anything.

**Check:** every command and field named in a skill exists. Dry-run the skill steps up to the plan.

### Step 7: Full trial
- One standard run on each sample app, **after asking you**, then your review of the leads.
- Report, per tool: known weaknesses found, time taken, leads produced, and anything not run.

**Check:** the build is done when attacks arrive intact, our rules fire on known weaknesses, and all leads reach the
review page. If PyRIT finds nothing promptfoo missed, I'll say so, and you decide whether to keep it on by default.

## 4. Risks

| Risk | Plan |
|---|---|
| Only about 2 GB of memory is free for garak's helper models | One at a time, on the CPU. If they don't fit, those probes are *not run* |
| The local 8B model is a weak attacker | Treat a clean PyRIT run as weak evidence, and say so in the report |
| Four prompts per probe is a small sample | Show the counts; never describe it as proof of safety |
| Too many leads to review | The separate "didn't refuse" group. After step 3, measure and adjust the sample |
| Helper-model licences: one is listed as "other" | Check the terms before baking it into an image that might be shared |

## 5. When I'll stop and ask
- Before the first live run on ExampleCo, and on DocRet (steps 3, 4 and 7).
- To approve PyRIT's goals (step 4).
- If a check fails in a way that means changing a decision in section 1.
