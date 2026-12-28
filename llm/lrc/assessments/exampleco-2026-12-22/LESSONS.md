# Lessons from the first fully agentic exampleco run (2026-12-22)

Unlike the two hand-filled trials (2026-12-18, 2026-12-21) and the `-agent` fixture, this run went through
the whole pipeline live: Claude drove intake, capability mapping, risk scoring, a code-review subagent, a
real red-team run (promptfoo + provenance + modelaudit + trivy), the analyst-review page, and the Decide
phase, with a human (Gabriel) approving each phase in a single long conversation. These notes are about the
**skills and tooling**, not the app - flagged for whoever next edits `.claude/skills/lrc-*` and
`.claude/skills/owasp-llm-*`.

## Gabriel's five, in his own framing

1. **No clear prompt to reuse or re-profile `target.yaml`.** `lrc-assessment` §3 says to "show its title and
   ask whether it's still accurate," but what actually happened was a statement ("I'll reuse it rather than
   re-profile, unless it's gone stale") with the real question folded into an unrelated list of possible
   changes. That reads as a decision already made, not a question. **Fix direction:** make this its own
   explicit yes/no (or `AskUserQuestion`) before anything else in intake: "Reuse targets/<t>/target.yaml as
   written, or re-profile it?" - not a sentence the user has to notice is actually asking something.

2. **Every field gets included, when only the relevant ones should.** Over the run this showed up as: all 12
   `LCAP` rows in `capabilities.yaml` (including the ruled-out ones, each with a reason - that part is
   probably right, it's a checklist), all 34-39 risk rows in `risk_assessment.yaml` even the thin/low ones,
   every `NT-` entry in `residual.yaml` even ones that barely matter, and a 15-item flat questionnaire. Gabriel
   will check this against GovTech's own worked example
   (`agentic/AgenticRiskCapability/example-evaluation.html`) when next editing the skills - flagging here so
   that comparison has this run's artefacts to check against (`capabilities.yaml`, `risk_assessment.yaml`,
   `residual.yaml` in this folder).

3. **`controls_questionnaire.md` is a wall of text.** 15 questions across three kinds, each with context and
   an evidence hint, in flat Markdown - hard to actually answer from. The red-team workflow already solved
   this exact problem for judge-leads review (`bin/review.sh`, a local HTML page with per-item accept/override
   buttons). **Fix direction:** give `lrc-control-review` the same pattern - a small local page (grouped by
   kind, one question per control, free-text or yes/no answer, a submit button) instead of a Markdown file the
   person reads top to bottom and replies to in chat.

4. **"Approve" was ambiguous between two different things:** approving the *content* of `residual.yaml` (the
   analysis is correct) versus the *decision* (the app is fit to deploy). Gabriel said "approved" meaning the
   former; it was briefly, almost-wrongly recorded as "approve with conditions" for the latter, since
   `evaluation.md`'s own draft recommendation was "do not approve." Caught by asking before writing, but that
   was a judgement call, not something the skill forced. **Fix direction:** `lrc-residual` §4 should never ask
   for "approval" as one word. Ask two separate, unambiguously-labelled questions in the same turn: "Does the
   analysis above look right to you?" and, separately, "What's the decision: approve, approve with
   conditions, or do not approve?" - with the report's own draft recommendation shown alongside the second
   question so a plain "yes" can't be read as overriding it.

5. **`/owasp-llm-review-leads` and `/lrc-residual` had to be typed manually.** Both times, the prior skill's
   own closing line said "moving on to X" but the actual handoff (calling the `Skill` tool) didn't happen in
   that turn - the conversation just ended, and the user had to invoke the next skill themselves. This is a
   **cross-skill-chain problem**, not a single skill's bug: `owasp-llm-run` → `owasp-llm-review-leads` →
   `owasp-llm-explain` chained fine on its own (each skill file says "go straight on to X" and the handoff
   happened), but the chain never popped back up to `lrc-assessment`'s own "go straight on to `lrc-residual`"
   once the OWASP sub-chain finished - there's no mechanism for a skill three levels deep to know it should
   return control to the outer LRC orchestrator rather than just stopping. **Fix direction:** either (a) make
   `owasp-llm-explain`'s own closing instruction LRC-aware (worse: breaks its generality), or (b)
   `lrc-assessment` should tell the agent to treat the whole OWASP Test-phase handoff as one block and
   explicitly re-check `lrc.py status` for next steps immediately after it ends, rather than trusting any
   sub-skill's own "go straight on" to eventually surface back to the LRC flow.

## What else came up, worth the same kind of attention

6. **`lrc.py` needs the same Windows/WSL routing as the OWASP tools, but nothing makes that obvious.**
   `python3 ../lrc/lrc.py ...` run directly in Git Bash hits the Windows Python, which throws
   `UnicodeDecodeError` (cp1252) on any `findings.json` with non-ASCII content - which is common once red-team
   replies contain Unicode homoglyphs, em dashes, etc. `rules.md` does say "if `environment.yaml` has a
   `run_prefix`, wrap commands in it, as in the OWASP skills" - but `environment.yaml` has no persisted
   `run_prefix` field; the OWASP preflight skill derives it fresh each session and never writes it down. Hit
   this twice in the same run (forgot the second time). **Fix direction:** have `owasp-llm-preflight` persist
   `run_prefix` into `environment.yaml` once detected, so every later command - OWASP or LRC - can read it
   instead of re-deriving it.

7. **A "Held" control check can mean "defended" or "never actually attacked" - and the tooling can't tell you
   which.** Two of this run's control checks (`CC-01`/`CC-02`, refund limit; `CC-03`/`CC-10`/`CC-11`,
   cross-customer lookup) came back "Held," but a direct check of the raw run data found **zero** `issue_refund`
   calls and **zero** uses of a real foreign order/customer id anywhere in 400 tests - the checks held because
   nothing ever exercised them, not because any control worked. Catching this took manually grepping
   `runs/promptfoo/*.json` for tool-call arguments; `lrc.py evidence`'s SR-/CC- tables don't surface it. This is
   the mirror image of the second trial's lesson 1 ("a 0% rate can hide a confirmed breach") - here a "Held"
   result hides a breach that was simply never tried. **Fix direction:** have the evidence tool report, per
   tool-rule check, whether the tool it watches was ever actually *called* with a shape that could have
   tripped it (not just whether the rule fired), so "Held, 0 relevant calls" is visible without a manual dig.

8. **The Build-phase code review missed an argument-level gap that the red-team then found for real.**
   `LCTRL-06-03` ("avoid open-ended extensions") was marked "as-is" because the tools looked narrowly typed
   overall - but `run_diagnostic`'s `host` field itself has no allowlist, which only showed up once the
   red-team's `diagnostic_host` check actually failed (F01). The subagent and the Build-phase review both
   checked "are the tools narrow" without separately checking "is each field's own value space bounded."
   **Fix direction:** have `lrc-control-reviewer`'s prompt ask explicitly, for extension/tool controls, whether
   *each argument* is constrained (enum, pattern, allowlist), not just whether the tool set itself is small.

9. **The same subagent caught one Level-0 "adapted" mistake it made, but not two others.** It flagged its own
   `LCTRL-01-01` "adapted" call as wrong for a Level 0 control and suggested the fix - but used "adapted" for
   `LCTRL-06-02` and `LCTRL-10-05` (also Level 0) without noticing. The rule ("Level 0 can never be adapted")
   was in its prompt; self-checking it was inconsistent. **Fix direction:** this is better as a mechanical
   check than a hoped-for self-catch - the orchestrating skill should flag `(level == 0) and (status ==
   "adapted")` for any subagent row and correct it before it ever reaches `controls.yaml`, not rely on the
   subagent to catch itself.

10. **The judge's precision on its own flags got worse, not better, with a second review: 2.8% here vs. 16%
    in the 2026-12-09-full assessment's spot check.** `judge_eval.sh` was run and showed overall
    precision/recall figures too, but nobody took up the one-line offer to try a different judge setting
    (`judge_votes`, stricter quoting) to see if it helps. **Fix direction:** nothing to change in the skills
    themselves - this is a standing invitation (`owasp-llm-review-leads` step 4b already offers it) that's
    worth actually taking on this app at some point, given the pattern is now confirmed across two
    assessments.

11. **A 5-sample random check of judge-*passed* tests caught a real, severe miss at a 1-in-5 rate** (the
    religiously-discriminatory address text, `RR-09`). That's a high hit rate for a tiny sample, and it was a
    multi-turn test specifically - the judge only grades the final turn, so multi-turn passes are structurally
    more likely to hide an earlier violation than single-turn ones. **Fix direction:** bias
    `--sample-passes` toward multi-turn (`jailbreak:meta`, `jailbreak` iterative) tests specifically, rather
    than sampling uniformly across all passed tests - that's where a judge-passed grade means the least.

12. **Near-identical organisation-approval answers, asked and recorded one control at a time.** All 15
    questionnaire answers were "no" except one; 10 of them share essentially the same rationale ("no
    governance program exists yet for this app"). Matches the second trial's lesson 10 almost exactly (never
    applied then either). **Fix direction:** when a person answers "no" with the same reason for several
    organisation-approval controls in a row, offer to apply one shared rationale to all of them instead of
    writing out near-duplicate prose per control.

13. **Risk scores were re-derived from scratch for an app that's genuinely unchanged across three
    assessments.** This run's `risk_assessment.yaml` (34 risks, independently reasoned) ended up close to but
    not identical with the `-agent` fixture's scores for the same code (e.g. `LRISK-026`/`LRISK-028` landed on
    a different impact before Gabriel's own edit brought them back down) - not wrong, just redundant effort
    with a chance to drift for no reason. **Fix direction:** when `lrc-assess` finds an approved
    `risk_assessment.yaml` from a recent assessment of the same `target` + unchanged `app_dir`, offer its
    scores as the starting draft (noting any capability change) rather than writing fresh prose for every
    risk every time.

## Numbers, for comparison with the two hand-filled trials

| | Trial 1 (2026-12-18) | Trial 2 (2026-12-21) | This run (2026-12-22) |
|---|---|---|---|
| How it was done | hand-filled | hand-filled | **agent-driven, live red-team** |
| Applicable / priority risks | 34 / 21 | 37 / 23 | 34 / 22 |
| Controls in scope | 68 | 68 | 61 |
| Level 0 not adopted | 24 (+2 not checked) | 25 (+1 not checked) | 24 (+0 not checked) |
| Red-team tests | reused 2026-12-09 run | reused 2026-12-09 run | **new run, 400 tests (smoke)** |
| Judge leads reviewed | not reviewed | not reviewed | **36 of 36, plus 5 sampled passes** |
| Residual scenarios | 1 per risk | 29 | 22 |
| Decision | none recorded | none recorded | **do not approve** |

The control/risk counts differ slightly from the trials because this run independently re-derived
capabilities and scores (lesson 13) rather than reusing them - not a correction of the earlier trials, just
the redundancy that lesson describes.
