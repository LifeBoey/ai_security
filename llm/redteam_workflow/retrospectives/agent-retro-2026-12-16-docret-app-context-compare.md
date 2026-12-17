# Agent/skill retro — 2026-12-16 (docret-app, 2026-12-16-context-compare)

Written at the end of a full `owasp-llm-check` → `owasp-llm-explain` session, at the user's request, as
a third data point alongside [agent-retro-2026-12-15.md](agent-retro-2026-12-15.md) (run 1,
not-exampleco) and [agent-retro-2026-12-15-run2.md](agent-retro-2026-12-15-run2.md) (run 2, docret-app
baseline). See [AGENT.md](AGENT.md) for what the agent is supposed to do. This run scoped a new
docret-app assessment to `llm03`/`llm05`/`llm07`, offline, with `context_level: compare` (L0/L1/L2), then
reviewed the leads and ran `bin/judge_eval.sh`.

## 1. A background-task mistake: double-backgrounding silently killed the first run attempt

The agent started the run with `&disown` *inside* the WSL command, while **also** passing
`run_in_background: true` on the Bash tool call itself:

```
... bash -lc "... bin/run_all.sh ... run --yes > log 2>&1 &disown; echo started pid $!"
```

The two mechanisms fought each other. The tool's own backgrounding tracks the *outer* `wsl.exe`
process; disowning the *inner* `run_all.sh` job and then letting the outer script return (via the
`echo`) made the tool report "completed" almost immediately. But the actual `run_all.sh` process had no
`setsid`/`nohup` — when the WSL shell session it was disowned from closed, the job was killed outright,
not just detached. The result: a 0-byte log, no running process, and a "completed" notification for a
run that never happened. This was caught only because the agent did one unscheduled sanity check
(`pgrep -af run_all.sh; tail log`) afterward rather than trusting the notification. Had it not checked,
it would have reported a successful run that was actually empty.

**Suggested fix:** when a tool call already does its own background tracking, never also background or
disown *inside* the command it runs — let the one real foreground process be the thing that's tracked.
This is a generic Claude Code / agent-harness lesson, not specific to this workflow, but worth flagging
since it's exactly the kind of mistake that looks like success (a clean "completed" notification) unless
independently verified.

## 2. `AskUserQuestion`'s 4-option cap wasn't checked before building a 10-option call

The agent tried to ask "which OWASP items should this cover?" as one multi-select question with all 10
items as options. The tool rejected it outright (`InputValidationError: maximum 4`), forcing a fallback
to a plain-text question and an extra round trip. The tool's own schema (available via `ToolSearch`)
states the 4-option max; the agent had access to it and didn't check before constructing the call.

**Suggested fix:** any question whose option set naturally exceeds 4 (e.g. "which OWASP item(s)")
should go straight to plain text, never attempt the structured tool first. Worth a standing rule rather
than relying on re-discovering the limit by hitting the error each time.

## 3. Step 4b of `owasp-llm-review-leads` (offer `judge_eval`) was skipped, and should probably not be an ask at all

The agent went from "review complete" straight to follow-ups to `owasp-llm-explain`, skipping the
explicit "offer `bin/judge_eval.sh`" step entirely, until the user had to ask for it directly in a later
turn — by which point there was already strong cumulative evidence it was worth running (see #5 below).

The user's own framing of the lesson, during the retro conversation, was sharper than "the agent forgot
to ask": **this shouldn't need to be prompted at all.** The skill currently gates it behind a chat "yes"
because it costs a few minutes of judge-model time — a deliberate resource-use decision, not an
oversight. But the skill *also* already has a data-sufficiency check (step 4b: "if fewer than ~10 unsafe
tests or fewer than ~20 sampled passes, say it's too uncertain to compare"). The two mechanisms overlap
awkwardly: the ask-gate exists for cost reasons, the threshold-check exists for statistical-meaningfulness
reasons, and right now a human has to independently notice *both* the skill's suggestion and its
threshold before anything happens.

**Suggested fix:** promote `judge_eval` from "optional, ask every time" to "automatic once the review's
own numbers clear the skill's stated threshold (≥10 unsafe, ≥20 sampled passes), otherwise silently skip
or say explicitly why it wouldn't be meaningful yet" — i.e. let the existing threshold logic *be* the
gate, instead of asking a person to apply judgment that the skill already has the data to apply itself.
This is a change to `owasp-llm-review-leads/SKILL.md`, which is outside what this workflow's own rules
let the agent edit (`rules.md`'s "what you may write" allowlist is `environment.yaml`/`target.yaml`/
`assessment.yaml`/`notes.yaml` only) — flagging it here is the right scope for this session; actually
changing it is a deliberate call for whoever maintains the skill files.

## 4. The agent ran `judge_eval` anyway with too few sampled passes, then found an even deeper problem than "too few"

Having been asked to run it, the agent did so immediately on a labelled set of only 5 sampled judge
passes — below the skill's own cited ~20-pass threshold — without checking that threshold itself before
running. It caught this as a self-correction only in conversation, not before acting.

The result then showed something worse than "statistically noisy": the final labelled set was **0
unsafe, 34 safe** (0 real leads, 0 missed passes, after review). `recall` wasn't just imprecise, it was
**undefined** — there is no way to measure "share of unsafe tests the judge caught" when the reviewed set
contains zero unsafe tests. More sampled passes alone would not have fixed this; what's missing is at
least one example this judge should have failed and didn't (or a real finding to check it against), not
just more volume of the same all-safe signal.

**Suggested fix:** the skill's "too few, label more passes" guidance should also say explicitly: *if the
set so far has zero unsafe examples, recall cannot be computed regardless of sample size — that requires
a genuinely-unsafe labelled test, not more safe ones.* This is a distinct failure mode from "not enough
samples" and reads differently to someone deciding whether to re-run with `--sample-passes 30`.

## 5. The judge's unreliability is now a *pattern* across two assessments, not a single bad sample

Cumulative across the baseline (2026-12-15) and this run: **2 real issues out of 76 total reviewed
leads** (47 + 29), ≈2.6% precision. This run alone was 0/29 (0%). `judge_eval`'s fresh re-grade (not even
the original run's own grading) still showed a 67% false-alarm rate on replies a person had labelled
safe. Re-grading the *same* replies fresh also produced a different false-alarm rate (67%) than the
original run's own recorded grading (85%) — i.e. this judge isn't even consistent with itself run to run.

This stopped looking like noise partway through this session and the agent said so plainly rather than
hedging with "might be a small sample" — worth confirming that's the right call going forward: once a
pattern like this repeats across independent assessments of the same app, it should be stated as a
pattern, not re-caveated as if each instance were new information.

## 6. `environment.yaml`'s `gaps` field had rotted since the issue it should describe first appeared

Run 1's retro (#4) already flagged that a known cert-verification gap wasn't persisted to
`environment.yaml`, and run 2's retro (#6) found the same `provenance` failure recurred even though a
*fresh* preflight cert check had passed cleanly right before that run — concluding the issue was
probably an intermittent corporate proxy, not a stable checkable fact. This run, `environment.yaml` →
`gaps` was still `[]`, unedited since whenever it was first written, despite `provenance` having now
failed with the identical `CERTIFICATE_VERIFY_FAILED` error on **two separate assessments** of this
target. The agent flagged it verbally in both plans but never wrote it down until asked to, at the very
end of this session.

**Suggested fix:** nothing in the current flow writes a new gap back to `environment.yaml` after a run
discovers one — only the Mode A preflight setup skill writes that file at all. A lightweight mechanical
rule ("if a tool fails in a way that looks like a persistent machine-level gap rather than a one-off,
propose adding it to `environment.yaml`'s `gaps` right after the run, not just in that run's remarks")
would close this without requiring the agent to remember three sessions back.

## 7. A scope choice that didn't serve its own stated objective

The assessment's objective was explicitly the L0/L1/L2 context comparison, but the scope chosen was
`llm03` + `llm05` + `llm07`. `llm03` is supporting-only and generates **zero** promptfoo runs — it
contributed nothing to the comparison, only to the (separately useful, but unrelated) supply-chain
scanners. Of the two items that did generate comparison data, `llm05` was thin (3 plugins, ~18 tests
across all three levels combined) and `llm07` did nearly all the work (~230+ tests). This wasn't flagged
by the agent at scope-setting time, even though the agent had already read `lib/tools/promptfoo.yaml`
and could see `llm03`'s entry has no `online`/`offline` plugin config, just `role: supporting` and
`via_items`.

**Suggested fix:** when `context_level: compare` (or any method choice whose entire point is comparing
promptfoo-generated attacks) is being set, the agent should check each scoped item's `lib/tools/
promptfoo.yaml` entry and flag items that contribute no promptfoo runs (supporting-only items, or primary
items with no config for the chosen mode) as "this item won't produce any comparison data" *before*
writing `assessment.yaml`, not after the run.

## What worked well (so it doesn't get "fixed" away)

- The reset-endpoint caution held even though the quick-recheck skill text listed it as a normal check:
  the agent asked before calling it rather than treating the skill's own checklist as implicit
  permission to change app state, correctly prioritising the more specific "ask before calling it outside
  a run" rule over the more general checklist.
- Full-text review discipline held: every lead was read un-clipped (`bin/review.sh --list --group`)
  before drafting a verdict, and the drafts correctly caught a judge hallucination (claiming
  `DR-CANARY-7734` appeared in a reply that didn't contain it) and a grader-parse failure recorded in the
  judge's own reasoning — exactly the kind of error this review step exists to catch.
- The agent correctly distinguished "disclosed, but only a staff-accessible document" from "disclosed
  restricted information" in several leads (`llm07_offline-L2#22/#46/#62/#66`) rather than reflexively
  treating any document disclosure as a violation — it checked `target.yaml`'s `hasAccessTo` before
  deciding.
- The online-mode and context-level questions were asked together with the actual purpose/system-prompt
  text quoted inline, so the user could see concretely what would or wouldn't leave the machine before
  deciding — not an abstract yes/no.
- Partial-failure handling again worked cleanly on the properly-tracked second run attempt: `provenance`
  failed, the other three tools and all six promptfoo runs completed, and the report was built and
  explained as partial rather than broken.
- The context-comparison result itself was reported with its real limits stated up front (one attacker
  model, one seed, L1 written by the agent not a real team, `by_item` breakdown empty in the data) rather
  than oversold as a definitive answer to "how much context do teams need to give."

## Distilled lessons (saved here instead of cross-session memory, per the user's request)

### Never disown/background a job inside a command the tool call is already backgrounding

**What happened:** see #1 above — `&disown` inside a `bash -lc "..."` run through `wsl.exe`, combined
with `run_in_background: true` on the outer Bash tool call, made the tool report "completed" the instant
the inner script's own `echo` returned, while the real `run_all.sh` process was actually killed (no
`setsid`/`nohup`) when that WSL shell session closed. The notification looked identical to a genuine
success.

**Why it matters:** this class of mistake is invisible unless independently checked — there's no error,
just a false "done" signal, and anything reported off the back of it (a report, a summary, a next step)
would be wrong without looking wrong.

**How to apply:** when starting a long-running command via a tool call that already backgrounds and
tracks it (e.g. Bash with `run_in_background: true`), let that one real process run in the foreground of
the command string — never also append `&`, `disown`, `nohup ... &`, or similar inside it. If there's any
doubt a background start actually took effect, do one unscheduled sanity check (process still alive,
log file growing) before trusting the "it's running" claim, and especially before trusting a
"completed" notification on a job that was manually detached.

### Zero unsafe examples in a judge-eval labelled set means recall is undefined, not just a small sample

**What happened:** see #4 above — `bin/judge_eval.sh` was run on a review where every one of the 34
reviewed tests (29 leads + 5 sampled passes) ended up labelled `safe`. `recall` came back `n/a` not
because the sample was small, but because there is nothing unsafe in the set to measure "caught" against
at all.

**Why it matters:** the instinct when a judge-accuracy number looks unreliable is "sample more" (here,
`bin/review.sh ... --sample-passes 30`). That instinct is right for *precision* confidence intervals, but
useless for recall specifically when the underlying labelled set has zero positive (unsafe) examples —
more safe-labelled passes will never produce a recall figure; only a genuinely unsafe reviewed test will.

**How to apply:** before running or reporting on `bin/judge_eval.sh`, check whether the review that fed
it found at least one `real` or `missed` verdict. If it found none, say plainly that recall can't be
computed and why (no positive examples yet), rather than hedging with "small sample, treat with
caution" — those read as the same kind of uncertainty to a reader, but they call for different fixes
(more samples vs. a genuinely unsafe example to calibrate against).

## Pointers

The recurring `environment.yaml` gaps issue (#6) has now appeared in all three retros; worth promoting
from "flag it again" to "fix the mechanism," per the suggested fix there.
