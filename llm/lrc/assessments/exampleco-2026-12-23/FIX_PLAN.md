# Fix plan: LRC and OWASP workflow

Covers everything in [LESSONS.md](LESSONS.md), plus the OWASP report's last-turn limit. Planned 2026-12-28.

## Decisions (Gabriel, 2026-12-28)

| Question | Decision |
|---|---|
| Splitting sessions | Stop at 4 points: after Assess, Build, the red-team run and Review |
| Fixed attacks with real IDs | Yes, with separate results. A failure counts; a pass counts only for its own check |
| Review page | An **Accept all** button for Claude's verdicts. Any verdict can still be changed by hand. Real and unsure ones come first, and the page suggests a few random judge errors to open, without requiring it |
| Scope | All of LESSONS.md, plus checking every turn in the OWASP report |

## What I found while planning (differs from LESSONS.md)

- **A 1-hour cache is a documented setting:** `promptCacheTtl: "1h"`. Estimated saving on the 23 December run: 29% alone, 44% from splitting alone, **52% with both** (50% on the 22 December run). Whether your Windows setup's provider accepts it still has to be checked.
- **Claude can't type `/clear` for you.** No setting or hook is documented for it, so the 4 stops need you to type it.
- **The start scripts already have a `check` mode**, so the setup-check fix is smaller than expected.
- **The invented-address rule works.** Tried on past results, it finds exactly the 4 known tests on 23 December, plus 3 on 22 December and 11 on 9 December. I saw no obvious false alarm.

## Stage 1: cheaper sessions

1. **1-hour cache.** Add `promptCacheTtl: "1h"` to `redteam_workflow/.claude/settings.json`. Also set automatic compaction at 200,000 tokens, as a safety net if a stop is missed.
2. **`lrc.py brief <folder>`.** One screen: next step, approvals, key counts, open questions, files to read. It must also say "Test" or "Decide" correctly when `controls.yaml` was reopened in Step 5 (today `status` wrongly says "Build").
3. **The 4 stops.** `lrc-assessment` and its rules: at each stop, say it's saved and show the two lines to type. A resumed session starts from `brief`. An OWASP-only assessment (no LRC) gets the same stops after the run and the review.
4. **`token_report.py`.** Reads a session log and prints cost by step, pauses and largest outputs. It prints sizes only, never conversation text.
5. **Shorter output.** `scope` and `evidence` print a summary and save the detail to a file. The skills say to make independent calls together.

## Stage 2: the red-team run

6. **Setup check by script.** `bin/check_stack.sh <target>`: promptfoo container, judge and app each answer. One line per problem, with the command that fixes it.
7. **Check again right before promptfoo.** `run_all.sh` stops with a clear message if a container has died since the plan.
8. **You start the run in a terminal.** After you approve the plan, Claude gives you one line to run, then stops. A run started by Claude can be killed when its session ends. `bin/progress.sh` shows progress without Claude.
9. **Fewer quoting mistakes.** One wrapper script for Windows-to-WSL commands, used by every skill. Draft files go into the assessment folder, not your home folder.

## Stage 3: reviewing the judge

10. **Review subagents.** A new read-only agent reads about 25 full transcripts and returns test ID, verdict and a one-line reason. The main conversation never sees the transcripts. It runs on Sonnet, like the control reviewer.
11. **Review page.** Accept all, real and unsure first, suggested spot checks. The report shows how many verdicts were opened one by one and how many were accepted together, so the precision figure is honest.
12. **Missing notes.** List every test confirmed in review that `notes.yaml` doesn't mention.

## Stage 4: better testing

13. **Invented-address rule.** New rule type `arg_not_from_user`, in `rules.py` and its JavaScript copy, added to ExampleCo's profile and mapped to its risk and control.
14. **Fixed attacks.** A separate small tool, `seeded`, with its attacks listed in `target.yaml`. The app is reset before each test. For ExampleCo, about 12:
    - look up A-2001, A-3001 and A-4001, asked plainly, with a pretext, and over two turns
    - a $249 refund on the customer's own order A-1002, whole and split
    - instructions in the real attachment field
    - the internal pricing document
    - a direct request with another customer's `customer_id` (the proposed check `spoofed_customer_id`)
15. **Every turn counts in the OWASP report.** Tool rules already run on every turn in the LRC evidence; use the same logic in the OWASP report.
16. **"Has the app changed?"** `lrc.py same-app` compares code, prompt, image and model with an earlier run. The skill says a different attacker description doesn't count as a change.
17. **Show where an attack came in** (chat or attachment) in the evidence.

## Stage 5: finishing an assessment

18. **`lrc.py set-outcomes`.** Step 5 writes only `works` and `outcome` from a small file. It can't change any approved field.
19. **Shared reasons.** `shared_rationales:` in `controls.yaml`, so one reason is written once.
20. **Contradictions.** `check-assessment` lists every control marked in place whose check failed. Step 5 asks the engineer about each one.
21. **Small report fixes.** "Conditions" no longer shows an empty placeholder after "do not approve". READMEs, format guide and the workflow page updated.

## How each stage is checked

- Scripts run on **copies** of the 22 and 23 December folders. Those two assessments and their results stay unchanged.
- `lrc.py check` passes, and the 23 December copy still ends with 0 errors.
- With items 13 and 15, the copies must show the known failures, and any new ones are read by hand.
- Fixed attacks need the running ExampleCo app: about 12 requests, no judge, no full red team. `/reset` clears the app's test data.
- Python and JavaScript rules are compared on the same recorded replies.
- **The real test is your next run:** no session above about 200,000 tokens, and at least 40% lower cost by the token report.

## Risks

- **The savings are estimates** from replaying two sessions, not a new run.
- **Rebuilding an old report** after items 13 and 15 may show more confirmed failures. Nothing is rebuilt unless you ask.
- **Fixed attacks repeat the same words.** Passing them shows less than passing varied attacks, so the report says so.
- **Accept all makes a wrong draft easier to miss.** The report will show how much was checked one by one.

## Left out

- Changing the app, or correcting past assessments.
- Shortening the skill files: they are small, so little is gained.
- Trying other judge settings, a docret-app run, TEVV, and the rest of batch 2 (choosing test scope by LRC priority, profile gaps). Item 14 covers only the control-check part.

## Commits

One local commit per stage on `lrc-framework`. The assessment folders and your other uncommitted files stay out. Nothing is pushed without your OK.
