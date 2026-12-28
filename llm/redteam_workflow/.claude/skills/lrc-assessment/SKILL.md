---
name: lrc-assessment
description: Entry point for an LLM Risk & Capability (LRC) assessment, the ARC-style risk evaluation of an LLM app that ends in a signed evaluation record (capabilities, risks, controls, red-team and control-check evidence, residual risks, deployment decision). Use when the user wants to assess, evaluate or sign off an LLM app's risks, start or continue an LRC assessment, or produce the evaluation report. Works out where the assessment is from its files and hands over to the right lrc-* or owasp-llm-* skill.
---

# LRC assessment: start here

Read `.claude/skills/lrc-assessment/rules.md` first. Its rules apply to every LRC step.

An LRC assessment takes one LLM app through six phases and ends with `evaluation.md`, rendered from the
assessment folder. The OWASP red-team agent supplies the profile (Intake) and the test evidence (Test).

## 1. Find the assessment
List `../lrc/assessments/*/manifest.yaml` and ask which app, or whether it's a new one. The user may say
"continue the App A assessment": match it to a folder. For a new one, the folder is
`../lrc/assessments/<target>-<today>/`, where `<target>` is the app's folder under `targets/` (ask, or create
the target through Intake). If that folder already exists, add a short suffix (`-2`, `-b`) and say so: never
write into an existing folder that has no `manifest.yaml` (it is something else, such as a hand-made trial).

For an existing folder ("continue <folder>"), run `python3 ../lrc/lrc.py brief <folder>`, tell the user in one or two
lines where it stands, and call the skill it names. Don't open the other files first: `brief` says which ones the next
step needs.

## 2. First time: the overview
For a new assessment, describe the flow in a few lines:
1. **Intake:** what you send (all optional except the URL), a machine check, the app's profile.
2. **Describe:** which of 12 capabilities the app has. The system owner approves.
3. **Assess:** which risks apply, scored before controls. The team approves the scores.
4. **Build:** the status of every control in scope, found in code or answered by you. An engineer approves;
   the version is then frozen.
5. **Test:** the OWASP red team runs against the frozen version (nothing runs without your yes), and you
   review the judge's calls.
6. **Decide:** results by risk and control, residual failure scenarios, and your decision.

Say that you'll stop four times and ask them to type `/clear` and one more line: it keeps the cost down, and nothing is
lost, because everything is in the files.

## 3. Intake (phase 0)
Ask for everything in **one** message. Each item is optional; say that a missing one leaves controls for the
person to answer by hand later:
1. The URL or endpoint (required for the red-team test)
2. The source code (a path), or "no code"
3. The system prompt
4. Deployment config (compose files, manifests, what sits in front of the app)
5. How replies are shown to users (UI, rendering)
6. Policies: data use, model and supplier choice, patching
7. Supplier evidence for the model (model card, contract terms)

Also ask once whether it's their own app or someone else's (owner or tester), unless the OWASP skills already
know.

Then hand over to the OWASP agent for the machine and the profile, exactly as `owasp-llm-check` would:
- `owasp-llm-preflight` if `environment.yaml` is missing or stale.
- `owasp-llm-profile-target` if `targets/<t>/target.yaml` doesn't exist for this app. If it does exist, ask this as
  **its own question, before anything else** (AskUserQuestion): "There's already a profile for <title>, last changed
  <date>. **Reuse it as it is**, or **re-profile the app**?" Show its rules (what must never be said or done) with it.
  Don't decide for the user, and don't bury this in a list. The profile's oracles and tool rules matter for LRC: they
  become control checks.

When both exist, write `manifest.yaml` (format in `ASSESSMENT_FORMAT.md`): `register_version` from
`../lrc/register/meta.yaml` → `version`, `code` as full / partial / none, `app_dir`, inputs received and
missing. Leave `redteam_assessment` empty. List every earlier red-team run of this target
(`targets/<t>/assessments/*/report/findings.json`) under `earlier_runs`, and ask once: "Has the app changed since
these runs (code, prompt, documents, model)?" First run `bin/do.sh lrc.py same-app <folder>`: it compares the code,
prompt, images and models with each run and says what it couldn't compare; ask only about that. Record the
answer as `same_app: "yes"`, `"no"` or `unknown`, with the reason in `basis`. **What the attacker was told about the app
(`purpose`, `context`), the test rules and the fixed attacks aren't part of the app:** a run with another purpose text
still tested the same app. Failures from an unchanged app still
count in Step 5; earlier passes never do. No approval is needed for the manifest; say what's in it.

Go straight on to `lrc-describe`.

## 4. Routing after intake

| `lrc.py status` says next | Skill |
|---|---|
| 1 Describe | `lrc-describe` |
| 2 Assess | `lrc-assess` |
| 3 Build | `lrc-control-review` |
| 4 Test, no red-team assessment yet | this skill, section 5 |
| 4 Test, set up or started | the skill `brief` names (`owasp-llm-run` or `owasp-llm-review-leads`) |
| 5 Decide | `lrc-residual` |
| nothing | Answer questions; offer `lrc.py render` if the files changed since `evaluation.md` |

## 5. Test (phase 4): hand over to the OWASP agent
The red team must test the **frozen** configuration (`freeze.yaml`).

1. **Reuse first.** List `targets/<t>/assessments/*/report/findings.json`. If one was run on the same
   configuration (`bin/do.sh lrc.py same-app <folder>`; ask the user about what it can't tell), offer to reuse it. Reusing a run made before the freeze is
   allowed only if the user confirms nothing changed since; say what can't be checked.
2. **Otherwise run one.** First set `manifest.yaml` → `redteam_assessment` to the new assessment's name (`<today>-lrc`,
   with a suffix if that folder exists): this is how a later conversation finds it, and how the OWASP skills know they
   are part of an LRC assessment. Then hand over to `owasp-llm-scope` with that name (it asks size, items and online
   mode), then `owasp-llm-run` (it shows the plan, waits for "yes" and gives the start command: **stop 3**), then
   `owasp-llm-review-leads` in the next conversation. Tell the user the LRC priority risks (`lrc.py scope <folder>`)
   so they can weigh which items matter most, but all 10 items stay the default.
   **Say what the size means before they choose:** a smoke run is fine for trying the process and any failure it finds
   is real, but its passes mean little, so it can't support a decision to approve. For a real decision, recommend a
   standard run.
3. **After the review.** When the user confirms the verdicts are final, that is **stop 4**. In an LRC assessment skip
   `owasp-llm-explain`: Decide reads the same report.
4. `proposed_checks.yaml` can't run yet (the OWASP agent doesn't accept LRC control checks; planned work).
   Say which proposed checks will stay untested.

When `brief` says 5 Decide, call `lrc-residual`.

## 6. After the decision
The assessment is complete when `residual.yaml` is approved with a signed decision. Remind the user of the
retest triggers recorded there. A change to the model, prompt, tools, documents or images needs
`lrc.py freeze <folder> --new` and a retest; the earlier phases stay valid unless a capability changed.
