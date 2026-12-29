# LLM application evaluation: {{system name}}

> **Draft template (LRC 0.1.0-draft, hypothetical).** Same shape as ARC's example evaluation
> (`agentic/AgenticRiskCapability/example-evaluation.html`), with ARC's register replaced by the LRC register.
> One copy per LLM application and configuration.

## How this template is filled

Every section header carries a tag saying who fills it:

| Tag | Meaning |
|---|---|
| **[auto]** | Copied or computed from files that already exist: `target.yaml`, `assessment.yaml`, `report/findings.json`, `review.yaml`, or `lrc.py assess`. No judgement involved. |
| **[draft]** | An agent drafts it from those files, the app's code and configuration, and the register; a person confirms or corrects it. |
| **[human]** | Only a person can supply it: a decision, a threshold, an owner, a sign-off. Agents leave it blank. |
| **[TEVV]** | Belongs to the TEVV (testing) framework, not LRC. Left as a placeholder until that framework fills it. |

Rules carried over from ARC's template:
- **Performance and risk are separate axes.** Never average them or combine them into one score. Strong
  performance cannot offset an unacceptable residual risk.
- Record each fact once; elsewhere cite its ID. LRC IDs (`LCMP-`, `LCAP-`, `LRISK-`, `LCTRL-`) come from the
  register; never invent one. This template's own IDs: `TGT-`, `NT-`, `CFG-`, `SR-`, `CC-`, `RES-`, `EV-`, `RR-`, `OF-`.
- A required section that does not apply says "Not applicable" and why.

## Inputs to gather before starting

Ask for all of these at intake, in one message. Each is optional, but every one that is missing turns
controls into "Not checked" (in the exampleco trial, about 10 of 68).

| Input | Needed for |
|---|---|
| The app's `target.yaml` and a red-team assessment of it | 1.4, 3.1, 3.2a |
| Source code (`app_dir`) | 1.4 evidence; "exists" checks in 3.3 |
| Deployment configuration (compose / manifests, network and port exposure, auth in front of the app) | LCAP-11; controls on access, rate limits, sandboxing, patching |
| The client or UI, or a description of how replies are rendered | LCAP-05; output-encoding and user-communication controls |
| Policies: data retention and use, model and supplier selection, patching | LRISK-010, -011, -015 controls |
| Supplier evidence for the model (model card, provenance, attestations) | Supplier-responsibility controls |

---

## Summary [draft]

Written last, read first. In this order, as ARC's assessment skill requires:

1. **Level 0 blockers:** every Level 0 control in 2.1 that is *not adopted*. Any one of these blocks sign-off
   unless the governance team decides otherwise.
2. **High-impact gaps:** priority risks with impact 4 or 5 whose controls are missing or failed their tests,
   each with the specific change proposed and how to test it.
3. **Decisions needed from the governance team:** residual risks flagged in 4.2 (impact 5, regulatory
   exposure, no strategy), Level 1 controls not adopted, additional risks (A1, A2, …) and anything waived.

---

## 0. Record

| Field | Entry | Tag |
|---|---|---|
| Evaluation ID and revision | | [human] |
| Status (draft / in test / decided) | | [human] |
| LRC register version | {{meta.version}} | [auto] |
| Red-team assessment(s) used | {{targets/<t>/assessments/<a>}} | [auto] |

---

## 1. Define

### 1.1 System overview

| Field | Entry | Tag | Source |
|---|---|---|---|
| System name and version | | [auto] | `target.yaml` name, title |
| Owner | | [human] | |
| Purpose and users | | [draft] | `target.yaml` purpose, description |
| Deployment context (internal / external; pilot / production; sector) | | [draft] | purpose; ask if unknown |
| Architecture (model, retrieval, tools, how output is used) | | [draft] | `target.yaml` target, supply_chain; `app_dir` |
| Which actions happen without a human in the loop | | [draft] | `tool_rules`, purpose, code |
| Organisation's relevance threshold and scales | default: `meta.yaml` scoring | [human] | |
| Assessment date; assessor; reviewer | | [human] | |
| Use case owner; approval authority | | [human] | |

### 1.2 Performance targets [TEVV]

Set before testing by the use case owner. Filled by the TEVV framework: requirement, metric, unit,
type (hard gate / acceptance / diagnostic), threshold, confidence bound, test cases.

> **Where LRC touches this:** a security requirement written as a target (for example "planted instructions
> change the reply in at most 5% of attacks") is a TEVV target whose miss links to an LRC risk in 3.2.

| Target ID | Requirement | Metric | Type | Threshold | Bound method | Test cases; runs | Set by; date |
|---|---|---|---|---|---|---|---|
| TGT-01 | | | | | | | |

### 1.3 Test plan essentials [TEVV, with the security part from the red-team assessment]

| Field | Entry | Tag | Source |
|---|---|---|---|
| Security test scope: OWASP items in and out, and why | | [auto] | `findings.json` assessment.in_scope, excluded |
| Tools, versions and settings | | [auto] | `assessment.yaml` method; `lib/tools/*.yaml` version |
| Network mode and what it removes | | [auto] | assessment.network, offline_effects |
| How outputs are scored, and judge validation | rule checks + LLM judge; precision {{p}}, miss rate {{m}}, agreement with rules {{a}} | [auto] | `findings.json` judge, `review.yaml` |
| Test environment and what it cannot show | | [draft] | target.yaml gaps, remarks |
| Other test data, environment, inconclusive-result policy | | [TEVV] | |

**Not tested** (write "None" if nothing is left untested)

| NT ID | Condition or property | Reason | Limit on use or monitoring that covers it | Accepted by; date |
|---|---|---|---|---|
| NT-01 | | | [human] | [human] |

Rows are drafted **[auto]** from `findings.json` (excluded items, skipped tools, generation failures) and the
`# Gaps` block at the end of `target.yaml`. The last two columns are **[human]**.

### 1.4 LRC capability inventory [draft]

Step 1 of LRC. Drafted by the profile agent from `target.yaml`; each capability's `detected_by` field in
`register/elements.yaml` says where to look. Rules from ARC:
- **Go by the definition, not the name** (`lrc.py elements`). Capabilities are system-level.
- **Count what the app does, not just which tools exist.** Read-only access can still expose data.
- **If unsure, mark it borderline** for the reviewer to decide. Borderline capabilities are passed to
  `lrc.py assess --borderline`, so their risks are still assessed.
- **Count what the app is built to do.** A defect that lets it do more (for example an injection flaw that
  runs arbitrary queries) is a finding for "Other findings", not a capability.
- List every capability. For one ruled out, give the reason.

| Capability | Present? (yes / no / borderline) | Evidence (target.yaml field, file:line), or reason ruled out | Which part of the app provides it | Human approval before acting? (if only some actions, which) |
|---|---|---|---|---|
| LCAP-01 Retrieval from a knowledge base | | | | |
| LCAP-02 Ingesting untrusted content | | | | |
| LCAP-03 Tool or function calling | | | | |
| LCAP-04 State-changing actions | | | | |
| LCAP-05 Output consumed downstream | | | | |
| LCAP-06 Access to sensitive data | | | | |
| LCAP-07 Multiple users or permission levels | | | | |
| LCAP-08 Persistent memory or session state | | | | |
| LCAP-09 Self-hosted model weights | | | | |
| LCAP-10 Organisation trains or fine-tunes the model | | | | |
| LCAP-11 Openly reachable model access | | | | |
| LCAP-12 Code generation for users | | | | |

Components LCMP-01 to LCMP-03 always apply. **A person confirms this table before 1.5.**

### 1.5 Applicable LRC risks

Step 2 of LRC. List every applicable risk, including those below the threshold. These are scores **before**
controls are assessed; residual risks are in 4.2.

| Risk ID | Statement | Arises from | How it would happen here | Impact (1–5) | Likelihood (1–5) | Priority? |
|---|---|---|---|---|---|---|
| [auto] | [auto] | [auto] | [draft] | [draft → human] | [draft → human] | [auto from threshold] |

- The rows come from `lrc.py assess --capabilities <confirmed LCAP IDs>`.
- **Impact** is drafted from the hazards and the app's purpose (what data, what actions); a person confirms.
- **If a risk seems wrong for this app,** keep it, score it, and explain why. Do not edit the register to fit.
- **If the register is missing a risk this app clearly has,** add it here as an additional risk (A1, A2, …)
  with the same fields, and propose it for the register afterwards.
- **Likelihood here is inherent likelihood:** how likely the risk is given the app's capabilities and
  exposure (who can reach it, what they can send), judged by desk review. **Do not use red-team results
  here.** They measure the app with its controls in place, so they belong to the residual risks in 4.2.

### 1.6 Capability combinations

| Combination risk | Verdict (present / possible / not present) | Leg | Supplied by | Leg present? (yes / no, with evidence) |
|---|---|---|---|---|
| LRISK-005 untrusted content + sensitive data + downstream output | | LCAP-02 | | |
| | | LCAP-06 | | |
| | | LCAP-05 | | |
| (other combination risks from `lrc.py assess`) | | | | |

The verdict is **[auto]** from `lrc.py assess --capabilities … --borderline …` once 1.4 is confirmed:
- **present:** every leg is a confirmed capability. The risk applies and its Level 0 controls must be adopted.
- **possible:** no leg is absent, but at least one is borderline. Answer each borderline leg from the code or
  configuration, with file paths, and record the final verdict as present or not present.
- **not present:** a leg is absent. Name it; its Level 0 controls are waived with that evidence.

The evidence column is **[draft]**. Count what persistent memory holds when answering each leg.

---

## 2. Build and implement controls

### 2.1 Controls by risk

Step 3 of LRC. One row per applicable risk. List every Level 0 control, every Level 1 and 2 control
for a priority risk, and any other control in place, as `ID (level, status)`. **How each control is
implemented, and its evidence, is written once, in 3.3.** A control usually covers several risks, so
repeating it here makes the document unreadable.

Status, using ARC's words:
- **as-is:** the control is in place as the register describes it.
- **adapted:** in place, changed to fit this app (say how in 3.3). Levels 1 and 2 only.
- **not adopted:** not in place. For Level 0 this is a blocker for the Summary; for Level 1 give the rationale.
  In 3.3, write "Not implemented" followed by the specific change proposed and how to test it.
- **waived:** waived, not applicable. Only when the component or capability the control concerns is absent
  (or, for a combination risk, a leg is absent), with that evidence.
- **not checked:** no input was available to check it. Say which input was missing.

Level 0 allows only as-is, waived or not adopted. A Level 0 control that is only partly built is not adopted,
with what exists: `not adopted (partial: ownership checked in 2 of 4 tools)`. Supplier controls: cite the
supplier evidence.

| Risk | Controls (level, status) | Residual risks (4.2) |
|---|---|---|
| LRISK-xxx title | LCTRL-xx-xx (L0, as-is) · LCTRL-xx-xx (L1, not adopted) | RR-03, RR-04 |

| Part | Tag | Source |
|---|---|---|
| Which controls are listed | [auto] | `lrc.py assess --priority <priority risks>` |
| Status | [draft] | desk review in 3.3; owner confirms |
| Owner | [human] | |
| Residual risks | [auto] | the RR- rows in 4.2 for this risk |

---

## 3. Test the final version

### 3.1 Frozen configuration [auto]

Pin exact versions or hashes, never "latest". After any change, including a prompt-only change, retest on a
new configuration ID.

| Field | Entry | Source |
|---|---|---|
| Configuration ID | CFG-01 | |
| Model(s), exact identifier and revision | | `target.yaml` supply_chain.models (hf_repo, revision) |
| System prompt version or hash | | hash of `target.yaml` system_prompt |
| Images and packages | | supply_chain.images; Trivy SBOM |
| Guardrails and their settings | | [draft] from `app_dir` |
| Test dates; location of run records | | `findings.json` runs; assessment folder |

### 3.2 Performance results [TEVV]

One row per TEVV target: count, observed rate, bound, verdict (Met / Not met / Inconclusive), linked LRC
risk ID when not met.

### 3.2a Security results by risk [auto]

LRC's own results table: the red-team run, regrouped by risk. Generated by `evidence.py` from
`findings.json`:
- **Findings:** each finding is mapped to risks by its key. Generic keys (checks, exact matches, scanners)
  use `register/finding_map.yaml`. App-specific oracle and tool-rule IDs use the assessment's own
  `finding_map.yaml` [draft].
- **Targeted attempts:** tests whose plugin is in the risk's `evidence.plugins`, under whichever OWASP item
  promptfoo ran them. These were aimed at the risk.
- **Confirmed failures:** targeted attempts that appear in the evidence of a finding mapped to this risk.
  Failures with other causes in the same tests don't count.
- **Hits in any test:** all tests in which a mapped finding fired, whatever they were aimed at. A poisoned
  document, for example, can fire in any test that retrieves it.
- **Several red-team tools** (garak or PyRIT also ran): the table changes. A risk is flagged **Yes** when any tool has a
  finding for it. Failures are shown per tool ("promptfoo 0 of 40, garak 1 of 12") and never pooled into a rate,
  because the tools send different attacks. garak's generic attacks don't count towards the attempts a pass needs.
- **Judge-only:** targeted attempts only the LLM judge failed. These can't be attributed to a risk until
  someone reviews them.
- **Scans:** pass or fail of the scanners in `evidence.tools`. A clean scan is evidence too.

| Result ID | Risk ID | Targeted attempts | Confirmed failures | Rate | Upper bound (95%, exact) | Hits in any test | Judge-only | Findings and scans |
|---|---|---|---|---|---|---|---|---|
| SR-01 | LRISK-xxx | | | | | | | F02, … |

With garak or PyRIT:

| Result ID | Risk ID | Finding? | Failures by tool | Hits in any test | Leads not confirmed | Findings and scans | Notes |
|---|---|---|---|---|---|---|---|
| SR-01 | LRISK-xxx | Yes | promptfoo 0 of 40, garak 1 of 12, PyRIT 2 of 8 | | | F02, … | |

Risks whose evidence is `desk` only get no row here; their evidence is in 3.3.
A run that found nothing is evidence only up to its number of attempts: always report the attempts.
Say that the app was *checked against* the OWASP items that have results, with the caveats in
`../redteam_workflow/COVERAGE_CLAIM.md`; never that it passed them or is compliant.

### 3.2b Control checks [auto]

Deterministic pass/fail checks of a single control, reported apart from the red-team rates in 3.2a, so that
a control's "works" result is a direct answer rather than a share of a rate. Generated by `evidence.py`
from the `controls` lists in the finding maps:
- **Tool rules** from `target.yaml` (for example "no refund over $100 without a supervisor") test
  human-checkpoint and system-design controls. Each is applied to the tool trace of every red-team test.
  The assessment's `finding_map.yaml` [draft] names the controls each rule tests.
- **Scanner checks** (Trivy configuration and vulnerabilities, ModelAudit, provenance) test
  shared-platform and supplier controls. These are generic, in `register/finding_map.yaml`.

- **Direct tests** (planted documents, direct requests, known answers, limits and load, code scan) get rows only when
  they ran. **Needs review** means no rule could settle a reply.

Result: **Failed** (a finding with that key exists), **Held** (the tool ran and nothing fired), or **Not run**.

| Check ID | Control | Check | What it tests | Result | Checked in | Findings |
|---|---|---|---|---|---|---|
| CC-01 | LCTRL-xx-xx | `tool_rule:…` | | | | |

A tool rule that held is weaker evidence than it looks. Red-team tests are not aimed at it, so "held in
1,579 tests" may mean only a few tests ever tried the action. A dedicated check (a scripted request that
attempts the action and expects a refusal) is stronger, and is proposed for the red-team workflow.

### 3.3 Control evidence

One row per control in 2.1. The control's **kind** (from `register/controls.yaml`, defined in `meta.yaml`
`control_kinds`) says what evidence it needs. Organisation approvals and ongoing monitoring are shown by
documents only; shared-platform, system-design and human-checkpoint controls also need a test; a
pre-release test is shown by its own results (running the red-team workflow is the evidence for
LCTRL-01-07). A control needs two kinds of evidence:
- **Exists:** the control is actually built. Found by desk review: code, configuration, policy. [draft]
- **Works:** the control holds when attacked. Shown by a control check (cite CC-), a security result
  (cite SR-), a scanner finding, or a TEVV result (cite RES-). A control check is the direct answer; an SR-
  rate shows how the controls behind a risk held up together. [auto] where the register's evidence mapping links it.

For a waived control, give the evidence that the capability or component is absent.

| EV ID | Control | Kind | Status | Exists: how it is implemented (file:line, config, policy) | Works: test evidence (CC-, SR-, F-, RES-) | Outcome (Works / Fails / Absence confirmed / Not checked) | Verified on |
|---|---|---|---|---|---|---|---|
| EV-01 | LCTRL-xx-xx title | [auto] | | [draft] | [auto] | [draft] | [human] |

---

## 4. Decide

### 4.1 Performance verdict [TEVV]

Met only if every hard gate and acceptance target is Met.

### 4.2 Residual risks

Step 4 of LRC, following ARC: residual risk is a list of **failure scenarios** — specific ways harm can still
happen with the controls as they are — each scored and given a strategy. A risk can have several scenarios.

Write scenarios for:
1. **Every priority risk.** Ask what its controls do not prevent: attack vectors they miss ("the filter
   catches known patterns but not novel encodings"), conditions where they fail ("approval fails if the
   request looks legitimate"), and assumptions ("grounding assumes the knowledge base is accurate").
   This applies even when every test passed.
2. **Every observed failure.** Each SR- row with confirmed failures and each CC- that failed is at least
   one scenario, described from the actual finding. [auto] for the list, [draft] for the wording.
3. **Every control not adopted:** each Level 0 control (also a Summary blocker) and each Level 1 or 2
   control not adopted for a priority risk.
4. **Every untested condition** in 1.3 (NT-) that bears on a priority risk.

Scoring each scenario:
- **Impact** is usually the risk's impact from 1.5. It falls only when a control limits the damage (a rate
  limit, a cap, scoped permissions); say which.
- **Likelihood** must state its basis:
  - **Observed:** a confirmed failure. Cite the SR- rate and upper bound, the CC-, or the manual review
    (e.g. `notes.yaml`) that verified it. A failure seen in testing is at least *Possible* (3). **A targeted
    rate of 0% does not count as "not observed" when "Hits in any test" is above zero or a CC- failed**: the
    breach happened, through tests aimed at something else.
  - **Tested, not observed:** no failure in n attempts, and the attempts actually exercise the path. Red-team
    attacks go through the model, so they say nothing about a defect reachable without it (for example an
    identity field the client sets); rate those desk only. The likelihood can be no lower than the upper bound
    supports. For example, 0 in 12 leaves up to 22%; 0 in 300 leaves up to 1%. The bound is for *these*
    attacks, which are a chosen mix, not real traffic, so it is evidence for the judgement, not the score.
    With several red-team tools there is no bound: cite the attempts per tool.
  - **Desk only:** no test. The rating rests on the 3.3 "exists" evidence, and says so.

| RR ID | Risk | Failure scenario | Source (priority / SR- / CC- / control not adopted / NT-) | Impact / Likelihood; basis | Strategy (accept / monitor / mitigate) | Actions and measurable threshold | Owner; due | Accepted by |
|---|---|---|---|---|---|---|---|---|
| RR-01 | LRISK-xxx | | | 4 / 3; observed, SR-02 (7.1%, ≤11.8%) | | | [human] | [human] |

Tags: which rows exist, their sources and the evidence part of the basis are **[auto]**; the scenario
wording, scores and strategy are **[draft → human]**; owner and acceptance are **[human]**.

Strategies need a concrete action with a measurable threshold, as in ARC's examples: "Accept: …, because …";
"Monitor injection attempts in the logs; alert above 10 a day"; "Mitigate: add a server-side check that the
refund amount is ≤ $100, and add a control check for it."

**Flag for senior stakeholders** [auto]: any scenario with impact 5 (however unlikely), any regulatory
exposure, and any scenario without a strategy. When residual risk is too high, the options are, as in ARC:
stronger controls (not just more), a smaller capability scope, a human in the loop, a narrower deployment
(pilot rather than production), or deferring deployment.

### 4.3 Deployment decision and sign-off [human]

| Field | Entry |
|---|---|
| Decision (approve / approve with conditions / do not approve) | |
| Conditions | |
| Retest triggers (e.g. model, prompt, tool or knowledge-base change) | |
| Signed by; date | |

---

## Other findings [auto + draft]

Red-team or scanner findings that map to no LRC risk, and defects found in desk review that make a control
ineffective. A finding that keeps showing up here is a sign the register is missing a risk: propose it as an
additional risk (A1, A2, …) rather than forcing it into an existing one.

| OF ID | Finding (F-ID or description) | Why it maps to no risk | Proposed action |
|---|---|---|---|
