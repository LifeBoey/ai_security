---
name: lrc-assess
description: LRC phase 2 (ARC Step 2, evaluate risks). Lists the risks that apply to an app from its approved capabilities, settles combination risks, drafts inherent impact and likelihood scores against the register's rubric, and writes risk_assessment.yaml for the team to approve. Priority and the controls in scope are then computed. Use once capabilities.yaml is approved.
---

# Assess: evaluate risks (ARC Step 2)

Read `.claude/skills/lrc-assessment/rules.md` first. Check that `capabilities.yaml` is approved
(`lrc.py status`); if not, go back to `lrc-describe`.

Inputs: `capabilities.yaml`, the register (`risks.yaml`, `hazards.yaml`, `meta.yaml` → `scoring`), `target.yaml`,
the app's code if given. Output: `risk_assessment.yaml` (format in `ASSESSMENT_FORMAT.md`).

## 1. Which risks apply
Run `python3 ../lrc/lrc.py scope <folder>`. It reads `capabilities.yaml` and lists:
- **Applicable risks**: baseline (every LLM app), capability, and combination risks whose capabilities are all
  present or borderline.
- **Combinations**: present, possible (a borderline leg) or not present.

**Settle every "possible" combination** from code or configuration before scoring: does the borderline leg
really supply what the combination needs here? Write `final: present` or `final: not present` with the
evidence for each leg in `legs`. Ask the person if you can't tell. A combination settled as not present drops out.

Keep risks that seem wrong for this app (ARC: you may not remove an applicable risk); score them low and say
why. If the app has a risk the register doesn't cover, add it under `additional_risks` (A1, A2, …) with a
title, its controls from the register, and the same score fields, and say so.

## 2. Draft the scores
For every applicable risk, write:
- `how`: one sentence on how it would happen **in this app** (name the tool, document or path).
- `impact` and `likelihood`, 1 to 5, against `meta.yaml` → `scoring.rubric`, and a `reason` that cites the
  rubric anchor ("Impact 4: other customers' personal data").
- `basis`: `E` (exposure: who can reach it, what they can send) and/or `D` (desk review of code, config or
  documents).

These are **inherent** scores, before controls. **Never use red-team results, earlier assessments' findings, or
known failures** to set likelihood: those measure residual risk in Step 5. Start impact from the risk's hazards
in `hazards.yaml`.

## 3. Review and approve
Write the draft, then run `python3 ../lrc/lrc.py scope <folder>` again: it now prints a short version, with the risks one
point from the threshold and the controls in scope by kind. It computes **priority** from the
threshold (`meta.yaml` → `scoring.threshold`, or `manifest.yaml` → `threshold`) and lists the **controls in
scope**: Level 0 for every applicable risk, Levels 1 and 2 for priority risks.

If an earlier LRC assessment of the same target has an approved `risk_assessment.yaml`, compare with it **now**, after
your own scores are written, never before: list the risks where impact or likelihood differs, with both reasons.
(Starting from old scores would just repeat them.)

Show the person:
- where your scores differ from the last approved assessment, if there is one;
- the count of applicable and priority risks, and the combinations settled;
- a short table of the risks **within one point of the threshold** either way, with your reasons. These are the
  scores worth a second look;
- any additional risks, and the count of controls now in scope by level.

Ask the team to review the scores and approve. They may change any score: edit it, note the change in the review
block's `notes`, and show the new priority count. On a yes, set the review block (rules.md).

Run `check-assessment` and fix any risk-assessment error. This is **stop 1** (rules.md): hand over to a fresh
conversation for Build.
