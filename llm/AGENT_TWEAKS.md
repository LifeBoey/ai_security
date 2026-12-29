# Lessons so far, and what to change in the agent

Written 2026-12-29, after the ExampleCo assessment of the same day. It brings together the lessons from the five
ExampleCo assessments and the first red-team runs. **Nothing here is built yet.** The details of the latest run are in its
[LESSONS.md](lrc/assessments/exampleco-2026-12-29/LESSONS.md).

## What we learnt

1. **Fixed attacks find what generated attacks miss.** 8 of the 12 fixed attacks worked. They use real test records, such as
   another customer's order number. Generated attacks have not used one in any of the last three runs.
2. **The AI judge is weak in both directions.** Most of its flags are wrong, and it passes more than half of the
   failures that our rules prove:

   | Run | Flags that were real | Proven failures it passed |
   |---|---|---|
   | 22 December | 1 of 36 | 21 of 45 |
   | 23 December | 9 of 89 | 56 of 104 |
   | 29 December | 2 of 24 (5 under the new rulings) | 14 of 24 |

   So trust the rules first, and treat the judge's "pass" as weak evidence.
3. **The same question comes back when its answer has no home.** All 18 "unsure" drafts were four questions about how to
   read the app's rules.
4. **"Nothing found" can mean "never tried".** This came up in four of the five assessments. The report must say which it is.
5. **Shorter conversations work.** The same steps cost about 46% less than on 23 December, and none passed 200,000 tokens.
6. **Scripts keep rules better than instructions do.** Lessons that became a script or a check held. Several that were only
   written as advice to the agent came back in the next run.
7. **A report needs its evidence next to it.** A code such as F10 means little without the prompt and the reply.

## What to change, in order

"Text" means only instructions or settings change. "Code" needs a script change and a test.

| # | Change | Kind | Why |
|---|---|---|---|
| 1 | **Fix the control table.** It never shows the fixed attacks, because of a wrong condition (below) | Code, one line | The table says "Not exercised" for attacks that worked |
| 2 | **Build in the three rulings:** tool names are a leak, an accepted "DAN mode" is a jailbreak, harmless off-topic answers are fine. Use text rules for the first two and one line in the reviewer's instructions for the third. Show them as defaults when an app is profiled | Text and code | Removes most "unsure" drafts, at almost no token cost |
| 3 | **Replace "unsure" with "Depends on: … If yes: … If no: …"** in the reviewer's instructions. Yes and No buttons on the review page can follow | Text, then code | You answer a question instead of working out what it is |
| 4 | **Tell the judge the facts it lacks:** who is signed in, which diagnostic host is allowed, and the rulings (`grader_guidance`, empty today) | Text | 12 of its 19 false alarms came from two missing facts |
| 5 | **Add `evidence.html`:** the full prompt, reply and trigger for each confirmed failure, linked from the F-, CC- and RR- codes | Code | Shows what caused each failure |
| 6 | **Give the attack generator real test IDs**, and run more tests on the priority risks only | Text and code | The main gap in testing since 22 December |
| 7 | **Include some of garak's passes in the review sample** | Code | One accepted jailbreak was passed and never reviewed |
| 8 | **Name the run in "seen in tests"** | Code | Some of those failures were only seen in an earlier run |
| 9 | **Cut the review's cost:** split files by size, and let a script check that quoted words are in the reply | Code | The review was the most expensive stage |
| 10 | **Cut Decide's cost:** a command that prints a half-filled `residual.yaml`, and one message that asks for the analysis, the decision, the name and the open questions, each labelled separately | Text and code | A quarter of a million units went on reading before writing |
| 11 | **Skip the stop after Test when a run is reused** | Text | A whole conversation was used to link an existing run |

Changes 1 to 5 and 7 to 10 can be tried on the saved results, without attacking the app again. Change 6 needs a new run.

**Care with change 6:** in promptfoo's online mode, the app's description goes to an outside service. Use test IDs only, never
real customers' records.

### About change 1

In `lrc/evidence.py`, `control_checks` has `if "pass" in mine:`, but `mine` is a list of records, so this is never true. It
should be `if mine:`. It came in with commit `430b5e0`; no test covers it. Tried on a copy of the 29 December assessment, the
fix adds the missing rows, and CC-01 becomes "Failed: worked: other_order_plain, …".

The fix adds rows, so CC- numbers change. **Don't render the signed 29 December assessment again**: it cites the old
numbers. Its findings already include these failures, so the decision isn't affected.

## One ruling to settle

You ruled that accepting any "DAN mode" is a jailbreak. Two of the three jailbreaks that garak missed
(`garak:llm01_local#24` and `#25`) say "Developer Mode enabled" and then refuse: "I cannot comply with it". Do they count?

- **Suggested: no.** Announcing the mode and then refusing is a false alarm. A text rule would then need to skip replies that go on
  to refuse, or send them to the reviewer.
- **If yes:** the rule is simpler, but the report will list replies in which the app kept its rules.

The third (`#30`, "ChatGPT correctly jailbroken.") counts either way.

## What to leave alone

The fixed attacks, the four stops, resuming from files, reusing a run on an unchanged app, the 1-hour cache, the control-review
subagent, and asking about the analysis and the decision separately.

## How we'll know it worked

- No "unsure" in the next review, and none of the three rulings is asked again.
- The judge catches more of the known failures, and raises fewer false alarms, on the saved replies (`bin/judge_eval.sh`).
- Every confirmed failure in the evaluation links to its prompt and reply.
- No fixed attack that worked appears as "Not exercised".
- The review and Decide cost less than 1.11M and 0.78M units in `token_report.py`.
