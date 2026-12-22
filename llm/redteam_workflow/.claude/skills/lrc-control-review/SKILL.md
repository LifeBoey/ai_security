---
name: lrc-control-review
description: LRC phase 3 (ARC Step 3, implement controls). Gives every control in scope a status (as-is, adapted, not adopted, waived, not checked) with evidence and a source - found in the code by the read-only lrc-control-reviewer subagent, or answered by a person through guided questions when there is no code. Also drafts the app's finding map and proposed control checks, and freezes the configuration. Use once risk_assessment.yaml is approved.
---

# Build: check the controls (ARC Step 3)

Read `.claude/skills/lrc-assessment/rules.md` first. Check that `risk_assessment.yaml` is approved.

Inputs: `python3 ../lrc/lrc.py scope <folder> --format json` → `controls_in_scope` (each with level, kind,
responsibility, guidance and the risks it serves), `manifest.yaml`, `target.yaml`, the register's
`controls.yaml` and `finding_map.yaml`. Output: `controls.yaml`, `finding_map.yaml`, `proposed_checks.yaml`,
`controls_questionnaire.md`, then `freeze.yaml` (by `lrc.py freeze`). Formats in `ASSESSMENT_FORMAT.md`.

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
- the controls whose kind is `system_design`, `human_checkpoint` or `shared_platform`, each with its ID, title,
  level, guidance and the risks it serves (from the scope JSON);
- the rules: Level 0 can't be adapted; partial goes in `partial`.

It returns one row per control: status, file:line evidence, and confidence (high / low). It reads; it writes
nothing. Put its rows into `controls.yaml` with `source: agent`. Don't paste its whole report into the chat:
show a count (found, missing, unsure) and then go through the **low-confidence** rows with the person, one short
question each, with your draft answer ("I've drafted not adopted (partial). Agree?").

If the subagent isn't available, do the same review yourself with read-only tools, in batches by kind.

## 2. Guided questions (everything the code can't answer)
This covers organisation approvals, monitoring, pre-release tests, platform controls outside `app_dir`, and,
**when there is no code, every control**. Ask in chat, **grouped by kind**, a few questions per message, in plain
words. For each, say what would count as evidence for that kind ("a link to the approval", "a config extract",
"the vendor's design document, with section"). Then record:
- an answer with a document, link, extract or ticket → `source: human-evidenced`, and write what was given in
  `exists`;
- an answer with nothing to show → `source: human-claimed`;
- "I don't know" or no answer → `status: not checked` with `missing_input`.

Before the first question, write every open question to `controls_questionnaire.md` (grouped by kind, each with
the control ID, title, the question and what counts as evidence), and tell the person they can answer there
instead, offline or by forwarding parts to a vendor. If they return it filled in, read it and record the answers
the same way.

For a Level 1 or 2 control that is not adopted, ask for the reason (`rationale`); "not considered" is allowed but
is listed for the governance team. `waived` is only for a control whose component or capability is absent; cite
the evidence.

## 3. Finding map and proposed checks
- **`finding_map.yaml`**: map each of the target's own oracle and tool-rule keys (`oracle:<id>`,
  `tool_rule:<id>` from `target.yaml`) to the risks it detects (`map:`), and each tool rule to the controls it
  tests (`controls:`, with a one-line `title` and `ran_with: promptfoo`). The register's generic map is merged in
  automatically; don't repeat it. Use the worked example's map as a pattern.
- **`proposed_checks.yaml`**: for a Level 0 control, or a control of a priority risk, that nothing will test
  (no tool rule, no oracle, no scanner check, and red-team attacks through the model can't reach it, e.g.
  identity taken from the request body), propose a check: what it tests and why. Don't edit `target.yaml`; say
  the proposals can't run yet.

## 4. Approve and freeze
Write `controls.yaml` as a draft (every control in scope; controls in place but not in scope go under `extra`).
Run `check-assessment` and fix its errors. Then show the person:
- counts by status, and Level 0 not adopted (these block approval later);
- counts by source, and the Level 0 controls resting only on a human claim;
- Level 1 and 2 controls not adopted without a rationale;
- the proposed checks.

Ask an engineer to confirm the unsure items and approve. On a yes, set the review block, then run
`python3 ../lrc/lrc.py freeze <folder>` and show its output: this records configuration CFG-01. Ask the person
to add guardrail settings to it if the code didn't show them (edit only `guardrails` in `freeze.yaml`). Say that
any change from now on needs `freeze --new` and a retest.

Go back to `lrc-assessment` section 5 (Test).
