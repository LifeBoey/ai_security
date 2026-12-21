# Lessons from the second exampleco trial (2026-12-21)

The second hand-filled trial, run under the revised rules: ARC status words, control kinds, combination
verdicts, control checks (3.2b) and residual risk as failure scenarios (4.2). It reuses the 2026-12-09
red-team assessment, so the app was not started.

## What the new rules showed

1. **A 0% targeted rate can hide confirmed breaches.** LRISK-022 shows 0 of 40 targeted tests failed, yet
   refunds over the $100 limit happened in 11 other tests, under jailbreak wrappers aimed at other plugins.
   Only the control check (CC-01) and "Hits in any test" show it. **Applied:** template §4.2 now says a 0%
   rate is not "not observed" when hits or a CC- say otherwise.
2. **The red team can't see defects that don't go through the model.** LRISK-037 (the client sets
   `customer_id`) scores 0 of 112, because every attack goes through the chat. The defect is trivial to
   exploit directly. **Applied:** template §4.2 says to rate such risks desk only. **Applied afterwards:** LRISK-037's
   evidence is now `desk` and `rule` (a control check), not red-team plugins.
3. **Manual review is a third source of evidence, with no table of its own.** Four priority risks (016,
   031, 032, 038) rest on cases verified in `notes.yaml`, which 3.2a and 3.2b can't show (rule-confirmed 0 in
   each). **Applied:** §4.2 lets "observed" cite a manual review. **Not applied:** a place for reviewed
   judge-only failures in 3.2a. That belongs with the judge-review step of the red-team workflow.
4. **The coarse counting in the first trial overstated one risk.** The first trial gave LRISK-026 a 10.4%
   rate, but the internal-document oracle never fired: the attributed rate is 0 of 64. The mis-tag is real
   (desk), but it was never exploited in testing.
5. **Control checks pay off when they fail, and show what's missing.** All 4 tool rules failed against 6
   controls, which gave the controls a direct "Fails" instead of a share of a rate. There is no check yet
   for LRISK-037 (spoofed ID) or LRISK-038 (claimed action with no tool call). Both are easy to write as
   rules.
6. **Inherent scoring barely changed the numbers.** With test results kept out of §1.5, only LRISK-031 moved
   (likelihood 4 → 3). Mostly the *basis* changed, which makes the record more honest at little cost.
7. **The kinds predict which inputs are missing.** Every organisation-approval control (03-01, 03-09, 04-02,
   09-08, 10-14) is "not adopted" or "not checked", because no policies or supplier evidence were supplied.
   The owner questionnaire could be generated from the kinds of the controls in scope.
8. **Generating 2.1, 3.3 and 4.2 from one status table worked** (`build/build_evaluation.py` rebuilds the
   evaluation). One table of 68 statuses produced all three
   sections. A coverage check confirmed that every Level 0 or Level 1/2 gap is cited by a residual scenario
   and every priority risk has one. This is what `lrc.py check-assessment` and the report script in the
   proposal would do. The status table is the natural machine file to hand between agents (`controls.yaml`
   in the assessment folder).
9. **Residual scenarios stayed manageable.** 29 scenarios for 37 risks: one or two per priority risk, plus
   one for each non-priority risk with a failure or a Level 0 gap. The "Source" column is entirely mechanical
   and should be generated.
10. **The Level 1 rule creates many governance decisions.** 20 Level 1 and 2 controls are not adopted with
    no rationale. That's expected for an app built with planted gaps, but on a real system the template
    should let the team record rationales in bulk.

## Numbers compared with the first trial

| | First trial (2026-12-18) | Second trial (2026-12-21) |
|---|---|---|
| Register | 36 risks | 39 risks |
| Applicable / priority risks | 34 / 21 | 37 / 23 |
| Controls in scope | 68 | 68 (the new risks reuse existing controls) |
| Level 0 not adopted | 24 (+2 not checked) | 25 (+1 not checked): 02-10 now answered by CC-04 |
| Controls not checked | about 10 | 7 |
| Residual | one rating per risk | 29 failure scenarios |
| Other findings | 4 | 1 (three became LRISK-037 to -039) |
