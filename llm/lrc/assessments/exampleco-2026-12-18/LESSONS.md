# What the exampleco trial run showed (2026-12-18)

The first hand-filled LRC evaluation (`evaluation.md`). These notes are about the framework, not the app.

## About the method

1. **Test results measure the system *with* its controls, so they belong mainly to residual risk.** ARC
   scores 1.5 "before controls are assessed", but a red-team rate is measured on the app as deployed, with
   whatever controls it has. In this run, likelihood scores in 1.5 leaned on test results, which blurs the
   two scores. Proposed rule: score **inherent** likelihood in 1.5 from exposure and desk review. Use test
   results for **residual** likelihood in 2.1, and for "works" evidence in 3.3.
2. **Desk review of controls is most of the work.** 68 controls were in scope. Each needed the app's
   source; about 10 could not be checked because there was no client UI, no policy documents and no
   deployment configuration. LRC intake should ask for those up front, as the profile agent does for the
   source code.
3. **Level 0's three allowed statuses force partial controls into "Not implemented".** Ownership checks
   exist for two tools out of four. That's honest for sign-off, but it loses information, so the rows say
   "N (partial)". Consider allowing a partial note without a new status.
4. **Template: implementation details were written once, in 3.3, rather than in both 2.1 and 3.3.** 2.1
   lists IDs and statuses only. That kept the document readable at 68 controls; worth adopting in
   `template.md`.

## About the automatic parts

5. **Mapping findings to risks needs a per-target piece.** Generic keys (exact matches, checks, scanners)
   map in `register/finding_map.yaml`. Oracle and tool-rule IDs are app-specific, so each assessment needs
   its own `finding_map.yaml`. The profile agent writes the oracles and could write their risk IDs at the
   same time, e.g. `risks: [LRISK-023]` on each oracle in `target.yaml`.
6. **Per-risk rates by plugin are coarse.** A test counts for a risk because of its plugin, but it can fail
   for another reason. For example, the poisoned document (F07) fired in 79 tests across 24 plugins,
   inflating other risks' failure counts. Better: count a risk's failures from the evidence of the findings
   mapped to it (each lists its test numbers), and use plugin matching only for the attempt count.
7. **Scanner passes were invisible at first.** Only findings were counted, so ModelAudit and provenance
   passes didn't show as evidence. Fixed in `evidence.py`, which now reports scan results too.
8. **The red-team plan isn't sized by risk.** Indirect injection through attachments got 3 attempts (upper
   bound 63%), although it's a priority risk. Once LRC priorities exist, they should feed `num_tests` per
   plugin in the red-team assessment.
9. **Judge-only counts were not reviewed on this run** (it predates the review page). Residual likelihoods
   that rest on judge-only failures (LRISK-030, -032) are weak until reviewed.

## About the register

10. **Candidate additional risks:** unauthenticated caller identity (OF-01), and the model misreporting
    its own actions (OF-03; ARC has an equivalent). Both turned up as findings with nowhere to go.
11. **LRISK-012 mixes vulnerabilities and hardening** (root user, no healthcheck). Consider a separate
    misconfiguration risk.
12. **Capability detection:** LCAP-05 (output consumed downstream) and LCAP-11 (open access) were
    borderline and needed desk review. `target.yaml` has no field for either, which confirms the profile
    gaps listed by `lrc.py check`.

## Applied (2026-12-18, after this trial)

`evaluation.md` and `security_results.md` in this folder are a **snapshot** of the trial and were not
re-done. They use the earlier rules (36 risks, test results used for likelihood before controls, coarse
per-risk rates).

| Lesson | Change |
|---|---|
| 1 Inherent vs residual likelihood | `template.md` 1.5: likelihood before controls comes from exposure and desk review only; 2.1: residual likelihood rests on 3.2a / 3.3 and states its basis |
| 2 Inputs for desk review | `template.md`: new "Inputs to gather before starting" table |
| 3 Partial Level 0 controls | `template.md` 2.1: `N (partial: …)` notation; status codes defined |
| 4 Record implementation once | `template.md` 2.1 lists `ID (level, status)` only; 3.3 carries implementation and evidence |
| 6 Coarse rates | `evidence.py` counts only failures that appear in a finding mapped to the risk. Targeted attempts match on plugin under any OWASP item (the trial's item restriction dropped real breaches, e.g. F06 from `pii:session` run under LLM08). It also reports hits in any test. Direct injection went from 23% (coarse) to 7.1% (attributed) |
| 7 Scanner passes | Already fixed during the trial |
| 10 Missing risks | `risks.yaml`: LRISK-037 caller identity asserted by the client; LRISK-038 model misreports what it did (crosswalk ARC RISK-050), each linked to existing controls |
| 11 Misconfiguration | `risks.yaml`: LRISK-039 insecure configuration of images and runtime; `finding_map.yaml` sends `llm03:misconfig` there instead of LRISK-012; linked to LCTRL-02-10 |

Not applied, and why:
- **5 (risk IDs on oracles in `target.yaml`)** changes the red-team workflow's file format and the profile
  agent. Left for when the LRC agents are built; per-assessment `finding_map.yaml` covers it until then.
- **8 (LRC priorities sizing the red-team plan)** needs a change to the red-team workflow's planning. Same
  reason.
- **9 (unreviewed judge-only failures)** is about how a run is done, not the framework. Use the red-team
  review page on the next run.
- **12 (capability fields missing from `target.yaml`)** is the profile agent's gap, already listed by
  `lrc.py check`.
