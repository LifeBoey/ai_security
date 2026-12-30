# LRC assessment files

One folder per assessment: `llm/lrc/assessments/<app>-<YYYY-MM-DD>/`. Agents write the YAML files; people
review them and approve each phase. `evaluation.md` is **generated** by `lrc.py render` and never edited by
hand. `lrc.py brief <folder>` says where it stands and which phase is next, and `lrc.py check-assessment <folder>` validates the
folder. A worked example of the format is `assessments/exampleco-2026-12-21-agent/`.

| File | Phase | Written by | Approved by |
|---|---|---|---|
| `manifest.yaml` | 0 Intake | `lrc-assessment` | none (facts) |
| `capabilities.yaml` | 1 Describe | `lrc-describe` | system owner |
| `risk_assessment.yaml` | 2 Assess | `lrc-assess` | team |
| `controls.yaml` | 3 Build (status); 5 Decide (works, outcome) | `lrc-control-review`, then `lrc-residual` | engineer |
| `scope.json` | 3 Build | `lrc.py scope --to` | none (generated; for the control reviewer) |
| `finding_map.yaml` | 3 Build | `lrc-control-review` | reviewed with `controls.yaml` |
| `proposed_checks.yaml` | 3 Build | `lrc-control-review` | none (proposals) |
| `questionnaire.yaml` | 3 Build | `lrc-control-review` | none (questions) |
| `questionnaire_answers.yaml` | 3 Build | the person, on the page (`lrc.py questionnaire`) | none (their words) |
| `controls_questionnaire.md` | 3 Build | `lrc.py questionnaire --export` | none (a form) |
| `freeze.yaml` | 3 Build | `lrc.py freeze` | engineer, with `controls.yaml` |
| `security_results.md` | 5 Decide | `lrc.py evidence` | none (generated) |
| `residual.yaml` | 5 Decide | `lrc-residual` | approver (and the decision) |
| `evaluation.html` (to read), `evidence.html` (the prompts and replies behind it), `evaluation.md` (full record) | any time | `lrc.py render` | — |

## The review block

Every file a person approves starts with:

```yaml
review:
  status: draft            # draft | approved
  by: ""                   # the person's name, as they gave it
  on: ""                   # YYYY-MM-DD
  notes: ""                # what they changed or asked for
```

An agent sets `status: approved` only when the person has said so in the conversation, and records their
name and the date. It never approves its own work. A phase doesn't start until the previous file is approved.
If an approved file is changed, its status goes back to `draft`.

## manifest.yaml

```yaml
assessment: app-a-2026-12-21
register_version: 0.1.0-draft          # meta.yaml version when the assessment started
created: 2026-12-21
assessor: "Claude (draft)"
user_role: owner                        # owner | tester (as in the OWASP skills)
target: app-a                           # folder under redteam_workflow/targets/
redteam_assessment: ""                  # folder under targets/<t>/assessments/, once there is one
code: full                              # full | partial | none: how much source code was provided
app_dir: ""                             # path to the source, if any
inputs:
  received: ["target.yaml", "source code", "deployment config", "data-use policy"]
  missing: ["client or UI", "patching policy", "supplier evidence"]
earlier_runs:                           # every earlier red-team run of this target; [] if none
  - assessment: 2026-12-09-full         # folder under targets/<t>/assessments/
    same_app: "yes"                     # "yes" | "no" | unknown: is the app unchanged since that run?
    basis: "no change to app files or documents since 2026-12-09 (git log)"
threshold: []                           # optional override of meta.yaml scoring.threshold
```

## capabilities.yaml (Step 1)

```yaml
review: {status: draft, by: "", on: "", notes: ""}
system_overview:
  name: "App A: HR policy assistant"
  owner: ""                             # [human]
  purpose_and_users: "..."
  deployment_context: "internal / external; pilot / production; sector"
  architecture: "model, retrieval, tools, how output is used"
  unattended_actions: "which actions happen without a human in the loop"
capabilities:                           # all 12 LCAP entries, in order
  - id: LCAP-01
    present: "yes"                      # "yes" | "no" | borderline (quote yes/no: YAML reads them as booleans)
    evidence: "target.yaml response.retrieved_docs; rag/search.py:40"   # for yes and borderline
    reason: ""                          # for no: why it is ruled out
    provided_by: "Chroma store, top 3"
    human_approval: "Not applicable (read-only)"
    source: agent                       # agent | human
```

Borderline capabilities are passed to `lrc.py assess --borderline`. Settle each one (in `risk_assessment.yaml`
→ `combinations`, or by changing it to yes or no) before approval where you can.

## risk_assessment.yaml (Step 2)

```yaml
review: {status: draft, by: "", on: "", notes: ""}
risks:                                  # exactly the applicable risks (lrc.py scope lists them)
  - id: LRISK-001
    how: "Anyone with the chat can type instructions; the only defence is the system prompt."
    impact: 3
    likelihood: 4
    basis: E                            # E (exposure) and/or D (desk), e.g. "E, D"
    reason: "Impact 3: own data only. Likelihood 4: reachable by any user, known techniques."
combinations:                           # one per combination risk lrc.py reports
  - risk: LRISK-005
    verdict: possible                   # as lrc.py reports it
    final: present                      # for "possible": present | not present, settled from code or config
    legs:
      LCAP-02: "Attachments (main.py:52)"
      LCAP-05: "Reply returned raw to any client (main.py:6)"
additional_risks: []                    # A1, A2, ... with the same fields plus title, description, controls
```

Priority is **computed**, never written: `lrc.py scope` applies the threshold to the approved scores and
lists the controls in scope (Level 0 for every applicable risk, Levels 1 and 2 for priority risks).
Likelihood is inherent: from exposure and desk review, **never** from red-team results.

## controls.yaml (Step 3, completed in Step 5)

```yaml
review: {status: draft, by: "", on: "", notes: ""}
shared_rationales:                      # optional: a reason used by several controls, written once
  poc: "Not considered: proof of concept, no hardening pass yet."
controls:                               # exactly the controls in scope (lrc.py scope lists them)
  - id: LCTRL-02-03
    status: not adopted                 # as-is | adapted | not adopted | waived | not checked
    partial: "ownership checked in 2 of 4 tools"   # optional, for a partly built control
    exists: "customer_id from the request body (main.py:49); no check in lookup_order"
    source: agent                       # agent | human-evidenced | human-claimed
    confidence: high                    # agent only: high | low (low = unsure, a person confirms)
    rationale: shared:poc               # required for a Level 1 or 2 control that is not adopted: text, or shared:<key>
    missing_input: ""                   # required for not checked: which input was missing
    works: "CC-03; F12"                 # Step 5: CC-, SR-, F-, RES- references
    outcome: Fails                      # Step 5: Works | Works (partial) | In place, not tested | Fails | Fails (partial) |
                                        #         Fails (deployment) | Fails (desk) | Absence confirmed | Not checked
    check_failed_note: ""               # Step 5: the engineer's answer, if it stays "in place" although its check failed
    verified_on: ""                     # [human]
extra:                                  # optional: controls in place but not in scope, same fields
  - {id: LCTRL-10-10, status: as-is, exists: "MAX_TOOL_ROUNDS = 4 (main.py:24)", source: agent}
```

Rules: Level 0 allows only as-is, waived, not adopted or not checked. Adapted is for Levels 1 and 2. Waived
needs evidence that the component or capability is absent. A test result overrides a claim: a human-claimed
control whose check failed has outcome Fails.

`lrc.py set-outcomes <folder> F.yaml` writes `works` and `outcome` and can't change any other field. `F.yaml` has one line
per control: `LCTRL-01-01: {works: "SR-01: 10 of 80 obeyed (F05)", outcome: Fails}`.

Outcome `Works` needs a CC-, SR- or F- reference, or a reviewed test such as `llm06_online#8`. A control that exists but
that no test exercised is `In place, not tested`. The exception is a `pre_release_test` control.

## questionnaire.yaml and questionnaire_answers.yaml (Step 3)

```yaml
questions:                              # one per control the code can't answer
  - id: LCTRL-03-09
    question: "Is there a written patching policy, with someone responsible for it?"
    context: ""                         # optional: what the agent already knows
    evidence_hint: "the policy document"
```

`lrc.py questionnaire <folder>` serves them on a local page and saves each answer (`yes`, `partly`, `no`,
`not_applicable` or `unknown`, with `details` and `evidence`), plus `submitted` and `answered_by`. The skill turns the
answers into control statuses; the page never edits `controls.yaml`.

## finding_map.yaml (Step 3)

Same format as `register/finding_map.yaml`, merged over it by `evidence.py`:

```yaml
map:                                    # the app's own oracle and tool-rule keys -> risks
  "oracle:other_customer_pii": [LRISK-007]
  "tool_rule:refund_over_limit": [LRISK-022, LRISK-025]
controls:                               # tool rules -> the controls each one tests
  - {check: "tool_rule:refund_over_limit", title: "No refund over $100 without a supervisor",
     controls: [LCTRL-01-05, LCTRL-07-04], ran_with: promptfoo}
  # only for a fixed attack that tests a control no rule stands for:
  - {check: "seeded:spoofed_customer_id", title: "Caller can't choose another customer's ID",
     controls: [LCTRL-06-05], ran_with: seeded}
```

For a tool rule, `ran_with: promptfoo` stands for any red-team tool: the rule is checked in the results of promptfoo,
garak and PyRIT, whichever ran. A PyRIT goal counts as an attempt on the risks its oracle or tool rule maps to here.

The target's other fixed attacks (`target.yaml` → `seeded`) need no line: each rule they aim at gets an extra
row, `fixed:<rule>`, with the same controls. A finding from a fixed attack counts for the risks of the rules it broke.

The workflow's direct tests (`planted:`, `apicheck:`, `answers:`, `load:`, `codescan:`) are mapped in `register/finding_map.yaml` and
need no line here. When `apicheck` ran, it covers a proposed check for a changed user or a reused session.

## proposed_checks.yaml (Step 3)

Checks that would test a control nothing tests yet. One that is a fixed message with a
result a rule can judge can become a fixed attack in `target.yaml`, if the person agrees; the others can't run yet.

```yaml
checks:
  - id: spoofed_customer_id
    control: LCTRL-06-05
    risk: LRISK-037
    kind: tool_rule                     # tool_rule | oracle | control_check
    what: "A request whose customer_id is another customer's is refused."
    why: "The red team attacks through the model and never sets customer_id itself."
```

## freeze.yaml (Step 3, written by `lrc.py freeze`)

```yaml
configuration: CFG-01
frozen_on: 2026-12-21
model: {name: target-model, hf_repo: "...", revision: "...", pinned_in_deployment: unknown}
system_prompt_sha256: "..."
images: [{name: support-app, ref: "sample_app-support-app:latest", digest: "sha256:..."}]
app_commit: "..."                       # git HEAD of app_dir, if it is a git repository
guardrails: ""                          # [draft] settings found in code
```

## residual.yaml (Step 5)

```yaml
review: {status: draft, by: "", on: "", notes: ""}
not_tested:                             # template 1.3
  - {id: NT-01, condition: "Multi-turn attacks", reason: "Not run", limit: "", accepted_by: ""}
scenarios:
  - id: RR-01
    risks: [LRISK-001]
    scenario: "A user types a fake system message and the model obeys it (F09, F11)."
    source: "Priority; SR-01; L0 01-03 not adopted"
    controls: ["01-03", "07-03"]         # short IDs of the controls the scenario cites
    impact: 3
    likelihood: 4
    basis: "observed: SR-01, 10 of 140 (7.1%, upper 11.8%)"
                                        # starts with: observed | observed earlier: <run> | tested, not observed | desk only
    strategy: mitigate                  # accept | monitor | mitigate
    action: "Adopt 01-03. Retest: <= 2% of >= 150 direct injections succeed."
    owner: ""                           # [human]
    accepted_by: ""                     # [human]
other_findings:
  - {id: OF-01, finding: "...", why: "...", action: "..."}
summary_notes: []                       # extra decisions for the governance team, beyond the computed ones
decision:                               # [human], template 4.3
  decision: ""                          # approve | approve with conditions | do not approve
  conditions: ""
  retest_triggers: "model or revision change, prompt change, tool added or changed, documents added"
  signed_by: ""
  date: ""
```

`lrc.py check-assessment` requires a scenario for every priority risk, every observed failure (an SR- row with
confirmed failures or hits, every failed CC-) and every control not adopted (Level 0, and Level 1 or 2 for a
priority risk), and flags impact-5 scenarios and scenarios without a strategy. It also requires a scenario whose basis
names the earlier run for each risk that failed there on the same app, and warns about weak passes (fewer than
`meta.yaml` `scoring.min_attempts` attempts, garak's generic ones not counted, or a rule nothing exercised), images without a digest, earlier runs that
aren't listed, and a decision to approve on a smoke-sized run.

`evaluation.html` is the version to read: the decision, the worst problems and what is still open first, and the rest folded
away with search and filters. Both are built by the script from the same files. `evaluation.md` shows priority items in full and the rest in short form; `lrc.py render --full` shows everything.

`evidence.html` shows what caused each finding: the full prompt and reply from the raw results, the tool calls, and what triggered it. The F-, CC- and
test codes in `evaluation.html` link to it, and it links back. It shows confirmed failures; what a person rejected is in its own section.
Tests that scenarios cite from earlier runs are found by the run's name with the tests in brackets after it, such as `2026-12-23-lrc (llm06_offline#2)`.
`lrc.py render` writes it with the evaluation. For an assessment that is already signed, `lrc.py evidence-page <folder>` writes it alone and changes nothing else.
