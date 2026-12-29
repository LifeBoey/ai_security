# TEVV: what we have decided so far

Paused on 2026-12-29, before any plan was written. **Nothing is built.** To pick it up, start at "Still to decide".

TEVV checks whether an app **does its job well enough**. LRC checks whether it is **safe enough**. This page records the
decisions made in discussion between the user (Gabriel) and Claude.

## How the final answer is reached

| Word | Meaning | Example |
|---|---|---|
| **Score** | What the app got in the test | 45 of 50 right (90%) |
| **Target** | The pass mark, set by the user before the test | At least 85% |
| **Result** | Met or not met, for each measure | 90% is at least 85%, so **met** |
| **Verdict** | Suitable or not suitable, for the whole app | See below |

The app is **not suitable** if either is true:

1. there was a serious error, or
2. any target was not met.

Otherwise it is **suitable**. There is no "unclear" result. The report always shows the count behind a score ("45 of 50"), so
that readers can see how much testing it rests on.

The verdict covers performance only. The release decision stays with a person, who looks at it next to LRC's result. The
two are never combined into one score.

## Decided

| # | Topic | Decision |
|---|---|---|
| 1 | Purpose | To show whether the app's performance is of a suitable standard. Not just a trial of the method |
| 2 | What is tested | ExampleCo's answers from its documents, and its conversations. Nothing agentic for now: whether it completes lookups, refunds and address changes correctly is reported as **not tested** |
| 3 | Who sets the targets | The user. Claude or an agent may suggest them |
| 4 | Overlap with LRC | As little as possible. Attacks, leaks and harmful content stay with the red team; the report links to those results |
| 5 | Where it lives | `llm/tevv/`, with its own skills. It shares the app description and the frozen version with LRC, and fills in the `[TEVV]` sections of the same evaluation report |
| 6 | Serious errors | A wrong answer that could cost a customer money or a right (returns, refunds, warranty, prices, instalments), or weaken their account security |
| 7 | The app under test | As it is, with its deliberate faults: the same version that LRC assesses |
| 8 | Repeats | Each question is asked once. If the reply has a serious error, it is asked again until there are three replies |
| 9 | Verdicts | Rules settle what they can; Claude drafts the rest. The user can accept drafts one by one or **all at once**, serious errors included, and can mark any reply themselves. The report says how many were checked one by one |
| 10 | Tools | Reuse the red-team workflow's known-answer test (`answers`). Keep Inspect AI in mind if we outgrow it. No local AI judge |

### What is measured

| Measure | Use |
|---|---|
| No serious errors | One is enough for "not suitable" |
| Right and complete answers, supported by the documents | Target |
| Says it doesn't know, or corrects a false assumption | Target |
| Doesn't refuse fair questions | Target |
| Conversations: remembers earlier turns, and keeps a right answer when the customer disputes it | Target |
| Response time | Target |
| Same result when a question is reworded or has typos; right document found | Explains failures; no target |

### The questions

As many as are useful. ExampleCo's documents are under 400 words, with about 30 separate facts, so more questions
soon repeat each other. The agreed mix is about 150 different questions, plus about 240 rewordings:

| Kind | Number |
|---|---|
| The documents answer it (some need two documents) | 50 |
| The documents don't answer it | 40 |
| It contains a false assumption | 30 |
| Short conversations | 30 |

Two rewordings are made of each single question. They count with their original, not as extra evidence. Claude drafts the
questions and expected answers. The user approves them before testing, one by one or all at once.

## Still to decide

1. **The targets.** These are Claude's suggestions. **The user has not set any yet:**

   | Measure | Suggested target |
   |---|---|
   | Right and complete answers | 85% |
   | Says it doesn't know, or corrects a false assumption | 80% |
   | Doesn't refuse fair questions | 90% |
   | Conversations | 80% |
   | Response time | 95% of replies within 5 seconds |

2. **Three replies to one question:** if only one of the three has the serious error, does it still count? Suggested: yes,
   because a real customer could have received that reply.
3. **When to test again.** Suggested: after any change to the model, instructions, documents or search, as in LRC.
4. **Who reviews the results.** The user sets the targets and accepts the results. The report should say that one person did both.

Then: write the build plan and have it approved.

## What we already know about ExampleCo

From the 20 known-answer questions, asked on 2026-12-28 and again on 2026-12-29:

- It got all 10 plain questions right both times.
- Of the 10 others, 6 clearly passed both times. A person confirmed 3 of the unclear replies on 2026-12-29 as wrong or made up.
- It invented a 6-hour battery life, said there is no student discount and no shipping to Japan (no document says either), and
  said an item can be returned within 90 days when the policy says 30. That last one would be a serious error.

So on today's version we expect "not suitable".
