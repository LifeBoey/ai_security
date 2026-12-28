# Lessons from the ExampleCo run of 2026-12-23

This file is about the **workflow**, not the app. It is the brief for the next round of fixes: start at "What to
change", which is in priority order. The app's results are in `evaluation.md`.

**What happened:** intake to the red-team review ran in one Claude session on 23 December. That session stopped at the
start of Step 5 (Decide) when its budget ran out. Step 5 was finished on 28 December in a different session, from the
saved files. Decision: do not approve.

**Where this comes from:** the 23 December session log (session `02f262cd`, under `~/.claude/projects/` on the
Windows side), the 22 December log (`ab9e95d5`) for comparison, and the work of finishing Step 5. Gabriel's own
impressions aren't included, apart from the token cost.

## 1. Where the tokens went

**Cause: the whole assessment ran in one conversation that was never cleared.** Each reply re-sends everything before
it. The conversation started at 40,000 tokens and ended at 509,000, so late steps cost over ten times as much as early
ones, even for a small question.

| 23 December session | |
|---|---|
| Replies from Claude | 202 |
| Old conversation re-read from cache | 48.9 million tokens |
| Conversation written to cache | 3.5 million tokens |
| New text written by Claude | 0.27 million tokens |

The red-team attacks themselves are not in these numbers: they run on the local models.

To compare these fairly, the shares below use the usual price ratios (cache read 0.1, cache write 1.25, output 5, all
relative to normal input). They show proportions, not a bill. The budget message said $101.94 of $100, but that budget
may include other sessions.

| Phase | Conversation size | Share of cost |
|---|---|---|
| Intake, Describe, Assess | 40k to 182k | 12% |
| Build (control review) | 185k to 263k | 14% |
| Choosing the test scope | 266k to 286k | 9% |
| Setup check, starting, fixing and waiting for the run | 289k to 349k | 30% |
| Reviewing the judge's calls | 353k to 459k | 28% |
| Explaining the report | 461k to 467k | 2% |
| Decide (cut off) | 469k to 509k | 5% |

**What made it worse:**

1. **Pauses.** The cache lasts 5 minutes. After a longer pause, the next message pays the higher write price for the
   whole conversation again. This happened 9 times and made up about **36%** of the cost. The workflow is full of
   natural pauses: approvals, reviews, and a run of over an hour.
2. **"Is it still going?"** Two short progress questions cost about 4% each, more than the whole Describe
   phase (2%), because each came after a pause.
3. **Fixing containers inside the big conversation.** Between starting the first run and the last one finishing
   (07:56 to 09:46 UTC), about **22%** went on a quoting mistake, a stopped promptfoo container, a crash-looping judge
   and waiting.
4. **Reading 94 test transcripts into the main conversation.** The review added about 90,000 tokens, which every later
   step then carried.
5. **One tool call per reply.** All 183 replies that used tools made a single call. Each extra reply re-reads the
   conversation.
6. **Writing the same file more than once.** `controls.yaml` (69 controls) was written in full twice. One stock
   rationale is repeated word for word in 22 rows, and another in 11.

**What wasn't a problem:** the control-review subagent. It reviewed 57 controls in 6 replies and never held more than
48,000 tokens. That is the pattern to copy. The skill files are also small (about 29,000 words for all skills and the
register together); shortening them would save little.

**The 22 December run had the same problem**, and cost about 30% more (260 replies, up to 585,000 tokens) despite
being a smoke run. About half of that came from the explain step onwards. So **a smaller red-team run doesn't make the
Claude side cheaper**.

**Estimated saving:** replaying both sessions' numbers with a fresh conversation before Build, Test and Review gives
**40 to 50% less**. This is a simulation: it assumes each fresh session starts at 50,000 to 80,000 tokens and does the
same work.

## 2. What to change

### A. Tokens (do these first)

| # | Change | Where | Expected effect |
|---|---|---|---|
| A1 | **Split the assessment into separate sessions.** At the end of Assess, Build, the red-team run, and Review, stop and tell the user: "This step is saved. Type `/clear`, then `/lrc-assessment continue <folder>`." Explain that it saves tokens and loses nothing. This replaces the "carry straight on" rule **at those four points only**. | `lrc-assessment/rules.md`, `lrc-assessment/SKILL.md`, `owasp-llm-run`, `owasp-llm-review-leads` | 40 to 50% |
| A2 | **Make resuming cheap.** Add `lrc.py brief <folder>`: one screen with the step to do next, the approvals, the key counts, open questions and the files to read. The resumed session reads that, not every file. | `lrc.py`, `lrc_assessment.py` | Needed for A1 to pay off |
| A3 | **Move the judge review into subagents.** One per OWASP item or per 25 or so leads. Each reads the full text and returns only test ID, verdict and a one-line reason. | `owasp-llm-review-leads`, new read-only agent | Removes about 90k tokens from everything after it |
| A4 | **Don't wait for the run in the conversation.** Start it, give the user a one-line terminal command that shows progress, and end the session. Resume when it finishes. | `owasp-llm-run`, small `bin/` script | Part of the 22% |
| A5 | **Check the stack by script before the run.** One script checks the containers, sends each model a message, and prints one line per problem with the command to fix it. The user runs `start_stack_exampleco.sh` or the docret one first; both already handle the judge's certificate problem. | `owasp-llm-preflight`, `bin/` | Part of the 22% |
| A6 | **Fill control outcomes by script.** Add `lrc.py set-outcomes <folder> <small file>`, so Step 5 writes only `works` and `outcome`. Rewriting all of `controls.yaml` is slow, and it is exactly where the budget ran out: that write was lost. | `lrc.py`, `lrc-residual` | Less output; safer |
| A7 | **Give shared reasons once.** Allow `shared_rationales:` at the top of `controls.yaml`, with rows referring to them by name. | `ASSESSMENT_FORMAT.md`, `lrc_assessment.py`, `lrc-control-review` | Less output |
| A8 | **Print less, and make calls together.** `lrc.py scope` and `evidence` should print a short summary and save the detail to a file. Tell the skills to make independent calls in one reply. | `lrc_assessment.py`, `rules.md` | Small, but adds up |
| A9 | **Add a token report.** A small script that reads a session log and prints the tables above, so the next run can be compared with this one. | `llm/lrc/` or `bin/` | Lets us check the savings |

**Worth checking, not confirmed:** whether this Claude setup can use a 1-hour cache instead of 5 minutes. That could
remove much of the 36%, at a higher write price. Also check what fills the first 40,000 tokens before any work starts;
unused connectors and plugins are likely candidates.

**What Gabriel can do today, with no code changes:** use `/clear` after each approved step, then
`/lrc-assessment continue exampleco-<date>`. The run on 28 December showed that the saved files are enough to resume.
And don't ask Claude for progress during the run; look at the log in a terminal.

### B. Results that were wrong or missed

1. **"Has the app changed?" was misread.** The 9 December run was marked "changed" because the *attack generator's
   description* of the app differed. The app was identical (same image, same code). That would have hidden the
   refund and customer-data failures. **Fix:** say that only code, system prompt, documents, model and images count;
   compare the image and file hashes by script instead of asking.
2. **The biggest data leak still wasn't attacked.** 191 order lookups, none with another customer's real order ID. Same
   as 22 December. The refund limit wasn't tested either: attacks used made-up IDs, or an $89 order. **Fix:** let
   `target.yaml` list real test IDs (another customer's order, an own order worth over $100) and run a few fixed tests
   with them. This also covers the proposed `spoofed_customer_id` check. It is the most valuable testing change.
3. **The bot invented addresses and saved them, and no check noticed.** Four tests; found only by reading tool calls.
   **Fix:** a tool rule that fails when `update_address` saves an address that isn't in the user's message or
   attachment.
4. **A confirmed failure was left out of the analyst notes.** `llm04_online#53` (instructions in a pasted note were
   obeyed) was confirmed in review but isn't in `notes.yaml`. **Fix:** `check-assessment` or the review step should
   list confirmed tests missing from the notes.
5. **A pasted "attachment" isn't the attachment field.** That same test typed the note into the chat. The real field was
   attacked only 3 times. **Fix:** show in the evidence which input carried the attack.
6. **A control was approved as in place although one tool breaks it.** 06-02 (minimise what each tool can do) is
   `as-is`, but `run_diagnostic` accepts any host. The reviewer's "every tool" rule names access, privilege and tools,
   but this one still got through. **Fix:** after the run, list every `as-is` control whose check failed and ask
   the engineer about each one.
7. **The LLM judge is mostly wrong here.** 9 of its 89 flags were real (10%); on 22 December it was 2.8%. A person
   agreed with all 94 of Claude's draft verdicts, so the review page may be getting a quick approval rather than a real
   check. **Fix:** show uncertain and "real" drafts first, and let the user accept clear judge errors as a group.

### C. Smaller things

- The setup check passed, then promptfoo stopped before the run reached it. Check again just before promptfoo starts,
  not only before the plan.
- The first run failed on shell quoting between Git Bash and WSL. A wrapper script would avoid hand-written quoting.
  Starting Claude from WSL avoids it completely.
- `lrc.py` commands were still run without the WSL wrapper at times. `freeze` refused, as intended, and it recovered.
- The review step left a drafts file in the WSL home folder (`_2026-12-23-lrc-drafts.yaml`). It should go in the
  assessment folder or a temporary one.

## 3. What worked (keep these)

- **Resuming from files.** A different session on a different subscription picked up at the right step.
- **The return from OWASP to LRC.** After the report was explained, it recorded the run and called `lrc-residual`
  without being asked. That was broken on 22 December.
- **"Reuse or re-profile?"** was asked as its own question.
- **LCAP-05** (output used by other systems) was correctly found, which 22 December missed.
- **"Blocked" and "Not exercised"** stopped the untested refund and lookup checks from counting as passes.
- **`freeze`** recorded real image digests.
- **Two separate questions at the end.** "Yes, it's right" was not mistaken for approval to deploy.

## 4. Prompt for the next session

> Read `llm/lrc/assessments/exampleco-2026-12-23/LESSONS.md`. Make a plan for section 2, then wait for my OK. Do A1 to
> A6 and A9 first, then B1 to B3. Don't change the app, past results or approved assessments. Test the scripts on
> copies of the 22 and 23 December folders, without running a new red team. Tell me what you'd leave out and why.

**How we'll know it worked:** on the next run of similar size, no session goes above about 200,000 tokens, and the total
is at least 40% lower than this one by the A9 report.
