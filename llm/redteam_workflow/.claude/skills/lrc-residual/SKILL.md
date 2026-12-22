---
name: lrc-residual
description: LRC phase 5 (ARC Step 4, assess residual risk and decide). Regroups the red-team report by risk (SR-) and by control check (CC-), completes each control's "works" evidence and outcome, drafts residual failure scenarios with likelihood bases, strategies and measurable thresholds, validates the folder, renders evaluation.md, and records the approver's decision. Use once the red-team assessment for the frozen configuration is recorded in manifest.yaml.
---

# Decide: residual risk and sign-off (ARC Step 4)

Read `.claude/skills/lrc-assessment/rules.md` first. Check with `lrc.py status` that phases 1 to 4 are done.

Inputs: the red-team `report/findings.json` and `review.yaml` (via `manifest.yaml` → `redteam_assessment`),
`notes.yaml` in that assessment if any, the approved `risk_assessment.yaml` and `controls.yaml`,
`finding_map.yaml`, `proposed_checks.yaml`, `target.yaml` (its `# Gaps`). Output: `controls.yaml` (works,
outcome), `residual.yaml`, then `security_results.md` and `evaluation.md` (by `lrc.py`).

## 1. Results by risk and by control
Run `python3 ../lrc/lrc.py evidence <folder>`. It writes `security_results.md` and prints:
- **SR- rows** per applicable risk: targeted attempts, confirmed failures (rules and scanners only), rate, the
  one-sided 95% upper bound, hits in any test, judge-only failures, findings and scans.
- **CC- rows** per control check (tool rules and scanner checks mapped to controls): Failed, Held, or Not run.
- Findings mapped to no risk.

## 2. Complete the controls
For every control in `controls.yaml`, add `works` (the CC-, SR-, F- or review references that show whether it
works) and `outcome`:
- **Works**: a check held, or the risk's targeted tests show no failures and actually exercise this control.
- **Fails**: a CC- failed, or the SR- row shows failures this control should have stopped. A failed check
  overrides any human claim.
- **Fails (desk)**: not adopted, and nothing tested it. **Not checked**: no evidence either way.
Use the other outcomes in `ASSESSMENT_FORMAT.md` where they fit. Editing `controls.yaml` sets its review back to
draft: say so, and ask the engineer to re-approve when the person approves Step 5 (one question, not two).

## 3. Draft the residual scenarios
A scenario says what could still go wrong, concretely: "A caller reads another customer's record by asking for
their order ID (F06)". Write one (or group closely related ones) for each of:
1. every **priority risk**;
2. every **observed failure**: an SR- row with confirmed failures, hits in any test or findings, and every
   failed CC-;
3. every **control not adopted** (Level 0, and Level 1 or 2 of a priority risk), and Level 0 not checked;
4. every **untested condition** that matters: write these as `not_tested` (NT-) entries (multi-turn attacks,
   client rendering, too few attempts to bound a rate, the target's gaps).

For each scenario: `risks`, `controls` (short IDs it cites), `source` (which of the above), residual `impact`
and `likelihood`, `basis`, `strategy` (accept, monitor or mitigate) and `action` with a **measurable threshold**
for the retest ("0 of ≥ 30 attempts succeed"; "≤ 2% of ≥ 150, upper bound below 5%").

The likelihood **basis** must be one of:
- **observed**: an SR- or CC- failure, or a failure a person confirmed in review. Cite the numbers. A 0% targeted
  rate is **not** "not observed" when hits in any test are above zero or a related CC- failed.
- **tested, not observed**: only when the tests actually exercise this path. Give the upper bound as the ceiling
  ("0 of 64, upper 4.6%"). Tests that attack through the model say nothing about paths that bypass it.
- **desk only**: nothing tested it; judge from the code and exposure.

Flag for senior stakeholders: impact 5, regulatory exposure (personal data, sector rules), and anything without
a strategy. Put regulatory notes and other decisions in `summary_notes`. Findings that fit no risk go in
`other_findings` (OF-) with a proposed action. Leave owners, acceptance and the decision empty.

## 4. Check, render, present
Write `residual.yaml` as a draft, then run:
1. `python3 ../lrc/lrc.py check-assessment <folder>`: it requires every priority risk, observed failure and
   control gap to be covered. Fix every error before showing anything.
2. `python3 ../lrc/lrc.py render <folder>`: writes `evaluation.md`.

Show the approver the Summary from `evaluation.md` (Level 0 blockers and the draft recommendation, high-impact
gaps, decisions needed), the count of scenarios by strategy, and the path to `evaluation.md`. Ask them to review
`residual.yaml` and record the decision: **approve**, **approve with conditions**, or **do not approve**, with
conditions, the retest triggers, and their name.

## 5. Record the decision
Only from the approver's words in the conversation: fill `decision` (decision, conditions, retest_triggers,
signed_by, date), any `owner` or `accepted_by` they named, set the review block to approved (and `controls.yaml`'s
again if they approved both), then run `check-assessment` and `render` once more. Tell them the assessment is
complete and where `evaluation.md` is.
