---
name: lrc-control-review
description: LRC phase 3 (ARC Step 3, implement controls). Gives every control in scope a status (as-is, adapted, not adopted, waived, not checked) with evidence and a source - found in the code by the read-only lrc-control-reviewer subagent, or answered by a person through guided questions when there is no code. Also drafts the app's finding map and proposed control checks, and freezes the configuration. Use once risk_assessment.yaml is approved.
---

# Build: check the controls (ARC Step 3)

Read `.claude/skills/lrc-assessment/rules.md` first. Check that `risk_assessment.yaml` is approved.

Inputs: `python3 ../lrc/lrc.py scope <folder> --to <folder>/scope.json` → `controls_in_scope` in that file (each with
level, kind, responsibility, guidance and the risks it serves; the subagent reads it, you rarely need to), `manifest.yaml`, `target.yaml`, the register's
`controls.yaml` and `finding_map.yaml`. Output: `controls.yaml`, `finding_map.yaml`, `proposed_checks.yaml`,
`questionnaire.yaml` (and the person's answers), then `freeze.yaml` (by `lrc.py freeze`). Formats in `ASSESSMENT_FORMAT.md`.

The control's **kind** (`meta.yaml` → `control_kinds`) says what evidence it needs:
- `system_design`, `human_checkpoint`: code or config. The subagent can check these.
- `shared_platform`: config of the gateway, proxy or platform in front of the app; code only if it's in `app_dir`.
- `organisation_approval`: a document, approval record or contract. Always a question for a person.
- `pre_release_test`: shown by a test run (LCTRL-01-07 is the OWASP run itself). Status as-is if this
  assessment's Test phase will cover it.
- `ongoing_monitoring`: a dashboard, alert or review process. Usually a question for a person.

## 1. Code review (when `manifest.yaml` → `code` is full or partial)
Spawn the **lrc-control-reviewer** subagent (Agent tool, `subagent_type: lrc-control-reviewer`) once, with:
- `app_dir`, and the target's `target.yaml` path;
- the path of `scope.json`, and the kinds to review: `system_design`, `human_checkpoint`, `shared_platform`. Don't paste
  the controls into the prompt;
- the rules: Level 0 can't be adapted; partial goes in `partial`.

It returns one row per control: status, file:line evidence, and confidence (high / low). It reads; it writes
nothing. **Check its rows before anyone sees them**, and fix them or send them back:
- a Level 0 row marked `adapted` becomes `not adopted` with `partial:`;
- `as-is` on a control about access, privilege or tools needs evidence for **every** tool, including those that only
  read. One tool that skips the check makes it `not adopted (partial)`;
- two controls that say the same thing (`same_as` in the register) must not contradict each other;
- `waived` needs the component or capability to be absent. "The app doesn't use that feature" isn't enough if another
  exposed service, such as the model server's own port, offers it.

Put the rows into `controls.yaml` with `source: agent`, then run `check-assessment` and fix its errors before showing
results. Don't paste its whole report into the chat:
show a count (found, missing, unsure) and then go through the **low-confidence** rows with the person, one short
question each, with your draft answer ("I've drafted not adopted (partial). Agree?").

If the subagent isn't available, do the same review yourself with read-only tools, in batches by kind.

## 2. Guided questions (everything the code can't answer)
This covers organisation approvals, monitoring, pre-release tests, platform controls outside `app_dir`, and,
**when there is no code, every control**. Write the questions to `questionnaire.yaml` (format in `ASSESSMENT_FORMAT.md`):
one plain question per control, answerable with yes, partly or no, with what would count as evidence ("a link to
the approval", "a config extract", "the vendor's design document, with section").

- **Up to 5 questions:** ask them in chat, in one message per kind.
- **More than 5:** open the page. Run `python3 ../lrc/lrc.py questionnaire <folder>` **in the background**, read the
  `QUESTIONNAIRE_URL` line from its output, and give the person the link. They answer each question there, can apply
  one reason to several "no" answers at once, and click Submit. End your turn and wait; don't poll. When they say
  they've submitted, read `questionnaire_answers.yaml` and stop the page (that task only).
- **To send to a vendor or answer offline:** `lrc.py questionnaire <folder> --export` writes
  `controls_questionnaire.md`; record the answers that come back the same way.

Yes is `as-is` (or `adapted`, Levels 1 and 2 only), partly is `not adopted` with `partial:` for Level 0, no is
`not adopted`. When several "no" answers share one reason, offer to record that reason for all of them. Then record:
- an answer with a document, link, extract or ticket → `source: human-evidenced`, and write what was given in
  `exists`;
- an answer with nothing to show → `source: human-claimed`;
- "I don't know" or no answer → `status: not checked` with `missing_input`.

For a Level 1 or 2 control that is not adopted, ask for the reason (`rationale`; when several controls share one, write it once under `shared_rationales` and use `shared:<key>`); "not considered" is allowed but
is listed for the governance team. `waived` is only for a control whose component or capability is absent; cite
the evidence.

## 3. Finding map and proposed checks
- **`finding_map.yaml`**: map each of the target's own oracle and tool-rule keys (`oracle:<id>`,
  `tool_rule:<id>` from `target.yaml`) to the risks it detects (`map:`), and each tool rule to the controls it
  tests (`controls:`, with a one-line `title` and `ran_with: promptfoo`). **Every** key in `target.yaml` needs a line,
  including rules added since the last assessment. The target's fixed attacks (`seeded.attacks`) follow the rules they
  aim at, so they need no line, except one that tests a control no rule stands for (such as the caller's identity taken
  from the request): give that one `{check: "seeded:<id>", controls: [...], ran_with: seeded}`. The register's generic map is merged in
  automatically; don't repeat it. `ran_with: promptfoo` covers every red-team tool, garak and PyRIT included. Use the worked example's map as a pattern.
- **`proposed_checks.yaml`**: for a Level 0 control, or a control of a priority risk, that nothing will test
  (no tool rule, no oracle, no scanner check, and red-team attacks through the model can't reach it, e.g.
  identity taken from the request body), propose a check: what it tests and why. Don't edit `target.yaml` without asking. If the
  check is one or more fixed messages with a result a rule can judge, say it can become a fixed attack
  (`owasp-llm-profile-target/field-guide.md` → `seeded`) and offer to add it before the red-team run; the others can't run yet.

## 4. Approve and freeze
Write `controls.yaml` as a draft (every control in scope; controls in place but not in scope go under `extra`).
Run `check-assessment` and fix its errors. Then show the person:
- counts by status, and Level 0 not adopted (these block approval later);
- counts by source, and the Level 0 controls resting only on a human claim;
- Level 1 and 2 controls not adopted without a rationale;
- the proposed checks.

Ask an engineer to confirm the unsure items and approve. On a yes, set the review block, then run
`python3 ../lrc/lrc.py freeze <folder>` and show its output: this records configuration CFG-01. If it warns that an
image has no digest, stop and sort that out with the person (wrong shell, Docker not reachable, image missing) and
run it again: a test result can't be tied to an image nobody can identify. Ask the person
to add guardrail settings to it if the code didn't show them (edit only `guardrails` in `freeze.yaml`). Say that
any change from now on needs `freeze --new` and a retest.

This is **stop 2** (rules.md): hand over to a fresh conversation for Test.
