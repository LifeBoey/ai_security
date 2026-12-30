# LLM Risk & Capability (LRC) register: hypothetical draft

> **What this allows you to say about the OWASP Top 10:** see [COVERAGE_CLAIM.md](../redteam_workflow/COVERAGE_CLAIM.md). An app can be called *checked*, with caveats, never *passed*, *compliant* or *certified*. A signed LRC record doesn't change that.

> **Proof of concept.** This register is modelled on GovTech Singapore's
> [Agentic Risk & Capability (ARC) framework](https://govtech-responsibleai.github.io/agentic-risk-capability-framework/)
> but covers LLM applications rather than agentic systems. Its content comes from the mitigations of the
> [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/) (`../LLM mitigations.txt`).
> Every control level is our proposal. Nothing here is endorsed by GovTech or OWASP.

LRC follows ARC's four steps for one LLM application:

| Step | What happens | Done by |
|---|---|---|
| 1. Identify capabilities | Which `LCAP-` capabilities the app has (components `LCMP-` always apply) | `owasp-llm-profile-target` in `../redteam_workflow`, from the app's `target.yaml` |
| 2. Evaluate risks | Which `LRISK-` risks apply; score impact and likelihood against the rubric in `meta.yaml`; priority is computed from the threshold | `lrc.py assess`; impact and likelihood before controls, from exposure and desk review (not red-team results) |
| 3. Implement controls | For each `LCTRL-` control in scope: in place, adapted, not adopted or waived | Desk review shows a control exists; red-team, scan and rule results show it works, depending on its `kind` |
| 4. Residual risk | What the controls don't prevent: accept, monitor or mitigate | Assessor and governance team, using the red-team results as evidence |

## Running an assessment with the agent

Open Claude Code in `../redteam_workflow/` (so its skills and subagent load) and type:

```
/lrc-assessment
```

It works out where the assessment is from its files, and carries on from phase to phase, stopping where a person
approves. At four points (after Assess, Build, starting the red-team run, and the review) it asks you to type `/clear` and
then `/lrc-assessment continue <folder name>`. A long conversation is what makes an assessment expensive; everything is
in the files, so nothing is lost. `python3 token_report.py --since <date>` shows what an assessment cost, step by step. The skills (in `../redteam_workflow/.claude/skills/`):

| Skill | Phase | Writes (in `assessments/<app>-<date>/`) | Approved by |
|---|---|---|---|
| `lrc-assessment` | Entry and routing; 0 Intake (hands over to the OWASP preflight and profile skills); 4 Test (hands over to `owasp-llm-scope` / `run` / `review-leads`, or reuses a run) | `manifest.yaml` | – |
| `lrc-describe` | 1 Describe: capabilities, from the profile, code and your answers | `capabilities.yaml` | system owner |
| `lrc-assess` | 2 Assess: applicable risks, combinations, inherent scores against the rubric | `risk_assessment.yaml` | team |
| `lrc-control-review` | 3 Build: control status and source, using the read-only `lrc-control-reviewer` subagent when there is code, guided questions otherwise; finding map; proposed checks; freeze | `controls.yaml`, `finding_map.yaml`, `proposed_checks.yaml`, `controls_questionnaire.md`, `freeze.yaml` | engineer |
| `lrc-residual` | 5 Decide: SR-/CC- results, works and outcome, residual scenarios, render, decision | `residual.yaml`, `security_results.md`, `evaluation.md` | approver |

File formats and the approval rules are in `ASSESSMENT_FORMAT.md`. A complete example is
`assessments/exampleco-2026-12-21-agent/` (trial 2 converted to these files). A walkthrough of the whole flow
for a made-up app is `docs/app-a-walkthrough.html`.

## Files

```
register/meta.yaml       scope, perspective, ID formats, control levels, scoring rubric and threshold, control kinds, evidence methods
register/elements.yaml   3 components (baseline) and 12 capabilities, each with how target.yaml shows it
register/hazards.yaml    9 hazards, mirroring ARC's
register/risks.yaml      39 risks, each with its OWASP items, the elements it arises from, and how to get evidence
register/controls.yaml   87 controls, listed per OWASP item in OWASP's order (LCTRL-<item>-<n>), each with a kind
lrc.py                   check and query the register; assessment commands (brief, status, scope, check-assessment,
                         questionnaire, freeze, same-app, evidence, set-outcomes, render, evidence-page)
lrc_assessment.py        the assessment commands' code
lrc_questionnaire.py     the local page for control questions (with questionnaire_template.html)
ASSESSMENT_FORMAT.md     the files in an assessment folder, the review block, and what check-assessment enforces
template.md              the evaluation an LRC assessment produces; every section tagged [auto] / [draft] / [human] / [TEVV]
lrc_brief.py             the one-screen summary a fresh conversation starts from (lrc.py brief)
lrc_html.py              builds evaluation.html, the readable report (lrc.py render)
lrc_evidence.py          builds evidence.html, the prompt and reply behind every finding (lrc.py render, or lrc.py evidence-page)
lrc_same_app.py          has the app changed since each earlier red-team run? (lrc.py same-app)
lrc_outcomes.py          fills works and outcome in controls.yaml, and nothing else (lrc.py set-outcomes)
token_report.py          where a Claude Code session's tokens went, by step (sizes only, no conversation text)
evidence.py              regroups a red-team findings.json by risk (3.2a) and by control check (3.2b)
register/finding_map.yaml  generic finding keys -> risks, and scanner checks -> controls (per-assessment
                           maps add oracle and tool-rule IDs)
assessments/exampleco-2026-12-18/   first hand-filled trial: evaluation.md, security_results.md, LESSONS.md (old rules)
assessments/exampleco-2026-12-21/   second trial under the revised rules, same red-team data
assessments/exampleco-2026-12-21-agent/   trial 2 in the agent file format; the worked example and test fixture
docs/app-a-walkthrough.html  step-by-step walkthrough of an assessment of a made-up app
FRAMEWORK_PROPOSAL.md    proposed ARC-style workflow (phases, agents, diagram); a draft for review
```

## How it differs from ARC

- **Capabilities are LLM-app properties**, such as retrieval, untrusted content, tools, state-changing
  actions, and output passed on to other systems. They are not agent abilities. `crosswalk`/`arc`
  fields point to the matching ARC elements and risks, so a system assessed under both can merge
  duplicates.
- **Controls are listed per OWASP item**, so the same idea can appear more than once. For example, least
  privilege is `LCTRL-01-04`, `LCTRL-02-03` and `LCTRL-06-04`. `same_as` links them.
- **Responsibility.** Each control is marked `deployer`, `supplier` or `shared`. For supplier controls,
  such as differential privacy in training, the deployer's job is to get evidence from the supplier.
- **Kind.** Each control has one of six kinds, taken from the ARC workflow diagram: organisation approval,
  shared platform, system design, human checkpoint, pre-release test, ongoing monitoring. The kind says
  what evidence the control needs (`meta.yaml` `control_kinds`). Running the red-team workflow is itself
  the pre-release test LCTRL-01-07, and supplies "works" evidence for the platform, design and checkpoint kinds.
- **Evidence.** Each risk lists the red-team plugins, scanners or `target.yaml` rule types that can test
  it, or `desk` when only review can.
- **Profile coverage.** Each capability records whether `target.yaml` captures it today
  (`profile_status`). Those not fully captured are the profile agent's gaps to close.

## Use

Needs Python 3.9+ with PyYAML.

```bash
python3 lrc.py check
python3 lrc.py elements
python3 lrc.py assess --capabilities LCAP-01,LCAP-02,LCAP-03,LCAP-04,LCAP-06,LCAP-07
python3 lrc.py assess --capabilities LCAP-02,LCAP-06 --borderline LCAP-05
python3 lrc.py assess --capabilities LCAP-01,LCAP-06 --priority LRISK-028 --format json
python3 lrc.py show LRISK-005 LCTRL-06-04 LCAP-05

# on an assessment folder (a name under assessments/, or a path)
python3 lrc.py status exampleco-2026-12-21-agent
python3 lrc.py scope exampleco-2026-12-21-agent
python3 lrc.py check-assessment exampleco-2026-12-21-agent
python3 lrc.py evidence exampleco-2026-12-21-agent
python3 lrc.py render exampleco-2026-12-21-agent
python3 lrc.py questionnaire <folder> [--export]
python3 lrc.py freeze <folder> [--new]
```

`assess` follows ARC's rule. Level 0 controls apply to every applicable risk. Level 1 and 2 controls
apply only to risks you mark as priority. Borderline capabilities count as present and are marked; a
combination with a borderline leg is reported as "possible", for the assessor to settle from the code or
configuration.
