# Rules for every LRC skill

Read this before acting in any `lrc-*` skill. The LRC (LLM Risk & Capability) framework is a hypothetical
adaptation of GovTech's ARC framework to LLM applications. It is a proof of concept: say so if asked.

## Paths
Claude runs in the **workflow folder** (`llm/redteam_workflow/`, the one with `bin/run_all.sh`). The LRC
framework lives next to it, in `../lrc/`:

- `../lrc/register/*.yaml`: the register (meta, elements, hazards, risks, controls, finding_map). **Read only.**
- `../lrc/lrc.py`: register and assessment commands. Run as `python3 ../lrc/lrc.py <command>`.
- `../lrc/ASSESSMENT_FORMAT.md`: the format of every file you write. Read the section for a file before writing it.
- `../lrc/assessments/<app>-<YYYY-MM-DD>/`: one folder per assessment. `<app>` is the target's folder name.
- `../lrc/assessments/exampleco-2026-12-21-agent/`: a worked example, for the **format** only. Never open it when the app being
  assessed is exampleco itself: you would copy its answers. The same goes for any earlier LRC assessment of the
  app you're assessing, until your own draft of that file is written; then compare. Work from the app's own code,
  profile and people. (Earlier **red-team runs** are different: Step 5 needs their failures.)

If `environment.yaml` has a `run_prefix`, wrap **every** `lrc.py` command in it, as in the OWASP skills. On Windows
this matters: outside WSL, `freeze` can't see the images and refuses to run.

## What you may write
Only these, inside the assessment folder: `manifest.yaml`, `capabilities.yaml`, `risk_assessment.yaml`,
`controls.yaml`, `finding_map.yaml`, `proposed_checks.yaml`, `questionnaire.yaml`, `residual.yaml`.
`lrc.py` writes `questionnaire_answers.yaml`, `controls_questionnaire.md`, `freeze.yaml`, `security_results.md` and `evaluation.md`; never write those yourself, and never
edit `evaluation.md` (change the YAML and run `lrc.py render`).

Never edit the register, `lrc.py`, the app under test, or the OWASP workflow's files. The OWASP skills own
`environment.yaml`, `target.yaml`, `assessment.yaml` and everything under `targets/`; reach them only by handing
over to those skills. If the register seems wrong for this app (a risk that doesn't fit, a missing control),
record it in the assessment (an additional risk, a note in the review block) and tell the user; don't change
the register.

Write files with the **Write tool** (not shell redirects), so the user sees each one.

## Phases and approval
The phases run in order: 0 Intake, 1 Describe, 2 Assess, 3 Build, 4 Test, 5 Decide. **The state lives in the
files only:** `python3 ../lrc/lrc.py status <folder>` reports which phase is done and which is next, from the
files and their `review:` blocks. Use it whenever you start or resume; never rely on memory of an earlier chat.

Each approved file has a `review:` block. The rules:
1. You write files as `status: draft`.
2. Summarise what the person should check (the few judgement calls, not every row), then ask for approval in
   chat. Ask for their name if you don't have it.
3. Only when they say yes in the conversation, set `status: approved`, `by: <their name>`, `on: <today>`,
   and `notes:` with any change they asked for. **Never approve your own work**, and never infer approval
   from silence or from a permission prompt.
4. A phase never starts until the previous file is approved. If an approved file is changed later, set it
   back to `draft` and say which later files may need another look.

Between approvals, carry straight on to the next step; the user shouldn't have to type "continue". Carrying on means
**calling the next skill with the Skill tool in the same turn**, not writing "moving on to X" and stopping. The OWASP
skills don't know they are part of an LRC assessment, so when one of their chains ends, you bring the flow back:
run `lrc.py status <folder>` and call the skill it names.

**Ask one thing at a time when it is a decision.** A decision is its own question, never a remark inside a list
("I'll reuse X unless you object" is not a question). Never ask for "approval" when two things could be meant.

## Where every statement comes from
- Capabilities: `source: agent` (you found it in code or the profile) or `source: human` (the person told you).
- Controls: `source: agent` (found in code or config, with file:line), `human-evidenced` (a person said so and
  gave a document, link, config extract or ticket), or `human-claimed` (a person said so with nothing to show).
  Write down exactly what evidence was given. A test result later overrides any claim.
- Risk scores are drafts against the rubric in `register/meta.yaml` → `scoring.rubric`; people approve them.

## What you never do
- Never use red-team results to score **inherent** likelihood (Step 2). They belong to residual risk (Step 5).
- Never write outcome `Works` without a test behind it. In place but untested is `In place, not tested`.
- Never treat a check that was `Not exercised` or `Blocked` as a pass (see `lrc-residual`).
- Never mark a Level 0 control `adapted`. Level 0 is as-is, waived (component absent, with evidence),
  not adopted (write `partial:` if part is built) or not checked (write `missing_input:`).
- Never fill owners, "verified on" dates, acceptance, or the decision. Only people do.
- Never call a judge-only red-team failure a confirmed finding.
- Never recommend fixes for the app beyond what ARC asks for: each residual scenario gets an action and a
  measurable retest threshold, phrased as the control to adopt.
- Never install, start or stop anything; the OWASP rules on this apply here too.

## How to talk to the user
Use the role in `manifest.yaml` → `user_role` (owner or tester), as the OWASP skills do. Speak in plain words;
use IDs (LRISK-007, LCTRL-02-03) alongside a short name, never alone. Ask grouped questions, a few at a time,
not one per message and not forty at once. Multiple-choice questions (AskUserQuestion) need 2 to 4 options.
