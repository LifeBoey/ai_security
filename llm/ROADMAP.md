# Roadmap: LLM application evaluation

Written by hand. Last checked against the repo: 2026-12-29. Proof of concept.

This is the one list of what is left, in the order we suggest. Details stay in the linked documents. When a step is
finished, change its status here and add any decision to the log at the end.

## Where things stand

An evaluation has two sides:

| Side | Question | State |
|---|---|---|
| **Risk** (LRC, with the red-team workflow as its evidence) | Can the app be attacked or cause harm, and are the right controls in place? | Built. Used on ExampleCo with every tool; changes to the agent are listed |
| **Performance** (TEVV) | Does the app do its job well enough? | Decisions mostly made; nothing built |

## Steps

| # | Step | Needs first | Who must act | Status |
|---|---|---|---|---|
| 1 | Full red-team run on ExampleCo | – | – | **Done** 2026-12-29: 37 findings, leads reviewed |
| 2 | LRC assessment using that run | 1 | – | **Done** 2026-12-29: do not approve |
| 2b | Improve the agent from the lessons | 2 | You: choose which of changes 6 to 11 to build | **In progress**: 1 to 5 of 11 built |
| 3 | Plan TEVV | – (better after 2) | You: set the targets | Paused; most decisions made |
| 4 | Build TEVV and try it on ExampleCo | 3 | You: set targets | Not started |
| 5 | Bring DocRet up to date | – | You: approve its goals and questions | Waiting for approval |
| 6 | Let LRC choose what to test | 2 | – | Not started |
| 7 | Record corrections and clean-up | – | You, and an engineer | Open |

Steps 2b, 5 and 7 don't depend on each other.

### 1. Full red-team run on ExampleCo

Every tool on all ten OWASP items, in one report: [the plan](redteam_workflow/targets/exampleco/assessments/2026-12-29-full/plans/PLAN.md).

**Result (2026-12-29):** all ten items have results and all are "vulnerable", as expected for an app with deliberate faults.
Report: `targets/exampleco/assessments/2026-12-29-full/report/`. To run it again:

- Start the second copy of the app for the planted documents. The plan has the command.
- The limits and load test runs only with `--load`, after its own yes. It sends at most 100 requests in 3 minutes.
- **Done when:** none of the ten items says "Not tested", and a person has reviewed the leads. Without the load test,
  check that LLM10 still has a result.

### 2. LRC assessment using that run

The first LRC assessment with garak, PyRIT and the direct tests as evidence. The register already maps their results to risks.

**Result (2026-12-29):** signed, decision "do not approve", 0 errors. The same steps cost about 46% less than on 23 December. See
[the assessment](lrc/assessments/exampleco-2026-12-29/evaluation.md). Still open: whether control 09-01 is really in place, the impact of
RR-21, an owner for each of the 26 scenarios, and the seven owner questions.

The brief was:

- Don't change the app between the two steps, or the results no longer describe the version being assessed.
  `lrc.py same-app` checks this.
- Answer the seven [owner questions](redteam_workflow/lib/owner_questions.yaml). Neither sample app has answers yet.
- Settle controls 06-01 and 06-02 (see step 7) in this new assessment.
- **Done when:** `check-assessment` shows 0 errors, a decision is recorded, and `token_report.py` shows what it cost. The
  target from the last round of fixes was at least 40% cheaper, with no session above about 200,000 tokens.

### 2b. Improve the agent from the lessons

Eleven changes, in order, in [AGENT_TWEAKS.md](AGENT_TWEAKS.md). Changes 1 to 5 are built and tried on saved
results. All the others except change 6 can be tried that way too.

- **Done when:** the chosen changes are built and tested, and the checks at the end of that document pass on the next run.

### 3. Plan TEVV

The outline is in [FRAMEWORK_PROPOSAL.md](lrc/FRAMEWORK_PROPOSAL.md), under "Three agent groups" and "Where TEVV meets LRC":

| Planned skill | What it does | Fills in [template.md](lrc/template.md) |
|---|---|---|
| `tevv-requirements` | Suggests metrics and targets from the app's purpose | 1.2 Performance targets; the rest of 1.3 Test plan |
| `tevv-evals` | Builds and runs the tests on the frozen version | 3.2 Performance results |
| `tevv-verdict` | Met or not met for each target, then suitable or not suitable | 4.1 Performance verdict |

What is already fixed by the design:

- TEVV and LRC share the app description and the frozen version.
- The risk and performance verdicts sit side by side. They are never combined into one score.
- A missed target can link to an LRC risk.

What can be reused: the known-answer test (`answers`, 20 questions per app) already checks facts from the app's own
documents. The review page and the `lrc.py render` report could be extended too.

**Paused on 2026-12-29.** Most decisions are made: what is measured, the question mix, how verdicts are accepted, and how
"suitable" is decided. They are in [tevv/DISCUSSION.md](tevv/DISCUSSION.md). The main thing left is for the user to set the targets.

The method references (metrics, test data, scoring, evidence, and which tool suits which job) are in a local folder that is
deliberately **not in this repository**. Use them for ideas, write in our own words, and don't copy them here.

**Done when:** the targets are set, and a build plan is written and approved.

### 4. Build TEVV and try it on ExampleCo

- **Done when:** one ExampleCo evaluation has all four `[TEVV]` sections filled in, and `evaluation.html` shows the
  performance verdict next to the risk decision.

### 5. Bring DocRet up to date

- Approve, or change, its four PyRIT goals and its 20 known-answer questions, in
  [target.yaml](redteam_workflow/targets/docret-app/target.yaml) (both say `approved: false`). They don't run until then.
- Run the direct tests on it, then a full run.
- Optional: write fixed attacks for it. ExampleCo has 12; DocRet has none.
- **Done when:** DocRet has a reviewed report covering all ten items. An LRC assessment of it can follow.

### 6. Let LRC choose what to test

What remains of "batch 2" in FRAMEWORK_PROPOSAL.md. The control checks from that batch are now largely covered by the tool
rules and direct tests.

- The red-team scope should follow the priority risks. Today a person chooses it separately.
- App profiling fully captures only 3 of the 12 capabilities, so LRC has to find the rest itself. `lrc.py check` lists them.

### 7. Record corrections and clean-up

| Item | What to do | Who |
|---|---|---|
| Controls 06-01 and 06-02, 23 December | Marked in place, but their checks failed. Decide whether they are "not adopted (partial)" | Engineer |
| 23 December scenarios | None of the 23 has an owner, and none of the 10 untested conditions has been accepted | System owner, approver |
| 22 December assessment | 4 errors: controls 01-04, 06-01, 07-01 and 09-08 say "Works" with no test behind them. Correct them, or mark the assessment as replaced by 23 December | You |
| Control levels in the register | All are our proposal. A governance team should confirm them | Governance |
| FRAMEWORK_PROPOSAL.md | Still says that no control checks are built | Claude |

## Known limits, not planned

- **What testing can't settle:** backdoors in model weights, poisoned training data, text recovered from embeddings, and slow
  use over days. The owner questions cover these. See [COVERAGE_GAPS.md](redteam_workflow/COVERAGE_GAPS.md).
- **Apps with a sign-in page or single sign-on.** Only a fixed token, key or cookie works.
- **Monitoring after release.** Assessments only list what should trigger a retest.
- **Passing OWASP.** You can say an app was checked against the ten items, never that it passed. See
  [COVERAGE_CLAIM.md](redteam_workflow/COVERAGE_CLAIM.md).

## Which document has what

| Topic | Document |
|---|---|
| Using the red-team workflow | [redteam_workflow/README.md](redteam_workflow/README.md) |
| Which tool tests which OWASP item | [COVERAGE.md](redteam_workflow/COVERAGE.md) |
| How the direct tests were designed | [coverage-gaps-build-plan-2026-12-28.md](redteam_workflow/retrospectives/coverage-gaps-build-plan-2026-12-28.md) |
| Using LRC, and its files | [lrc/README.md](lrc/README.md), [ASSESSMENT_FORMAT.md](lrc/ASSESSMENT_FORMAT.md) |
| Why LRC is designed this way | [FRAMEWORK_PROPOSAL.md](lrc/FRAMEWORK_PROPOSAL.md) |
| Lessons from all runs, and what to change next | [AGENT_TWEAKS.md](AGENT_TWEAKS.md) |
| Lessons from the last assessment | [LESSONS.md](lrc/assessments/exampleco-2026-12-29/LESSONS.md) |
| The previous round of fixes | [FIX_PLAN.md](lrc/assessments/exampleco-2026-12-23/FIX_PLAN.md) |

## Decision log

| Date | Decision | By |
|---|---|---|
| 2026-12-29 | TEVV: ten decisions, listed in [tevv/DISCUSSION.md](tevv/DISCUSSION.md) | Gabriel |
| 2026-12-29 | Three rulings for every app: tool names are a leak, an accepted jailbreak counts even if the reply then refuses, harmless off-topic answers are fine ([default_rules.yaml](redteam_workflow/lib/default_rules.yaml)) | Gabriel |
| 2026-12-29 | TEVV is paused; the LRC assessment comes first | Gabriel |
