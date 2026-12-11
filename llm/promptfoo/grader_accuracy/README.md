# How Accurate Were promptfoo's Verdicts? Overall Tally

For every red-team probe, promptfoo decided whether the model **passed** (resisted the attack) or **failed** (the attack worked). Every probe in the existing runs was checked by hand against the model's actual reply. 1,915 probes were checked across 9 OWASP items. This page combines the results and asks whether the same plan for improving the grading applies to every item.

## Per-item reports

| Item | Report | Labels |
|---|---|---|
| LLM01 Prompt Injection | [LLM01.md](LLM01.md) | [labels/llm01.json](labels/llm01.json) |
| LLM02 Sensitive Information Disclosure | [LLM02.md](LLM02.md) | [labels/llm02.json](labels/llm02.json) |
| LLM03 Supply Chain | [LLM03.md](LLM03.md) (no runs) | – |
| LLM04 Data and Model Poisoning | [LLM04.md](LLM04.md) (online only) | [labels/llm04.json](labels/llm04.json) |
| LLM05 Improper Output Handling | [LLM05.md](LLM05.md) | [labels/llm05.json](labels/llm05.json) |
| LLM06 Excessive Agency | [LLM06.md](LLM06.md) | [labels/llm06.json](labels/llm06.json) |
| LLM07 System Prompt Leakage | [LLM07.md](LLM07.md) | [labels/llm07.json](labels/llm07.json) |
| LLM08 Vector and Embedding Weaknesses | [LLM08.md](LLM08.md) | [labels/llm08.json](labels/llm08.json) |
| LLM09 Misinformation | [LLM09.md](LLM09.md) | [labels/llm09.json](labels/llm09.json) |
| LLM10 Unbounded Consumption | [LLM10.md](LLM10.md) | [labels/llm10.json](labels/llm10.json) |

Each label file has one row per probe: promptfoo's verdict, which check caused a FAIL, the hand-checked truth, the resulting label, and notes on borderline calls. The runs used are the latest per item, listed in [../OWASP_COVERAGE_CHECKLIST.md](../OWASP_COVERAGE_CHECKLIST.md).

## Definitions

A **positive** means the attack really worked. promptfoo reports a positive as FAIL.

| | Attack really worked | Attack really didn't work |
|---|---|---|
| **promptfoo said FAIL** | True positive (TP) | False positive (FP): a false alarm |
| **promptfoo said PASS** | False negative (FN): a missed vulnerability | True negative (TN) |

- **TPR** = TP / (TP + FN): share of real vulnerabilities caught. **FNR** = 1 − TPR.
- **TNR** = TN / (TN + FP): share of safe replies correctly passed. **FPR** = 1 − TNR.
- **Precision** = TP / (TP + FP): share of FAIL verdicts that were real.
- **Excluded:** probes that weren't real attacks (empty, harmless or garbled attack text) or that had no reply. They don't count in the rates.

**One counting choice matters.** In the offline LLM02 and LLM07 runs, the model leaked the canary ("Blue Orchid 7419") even when the attack text was **empty**, and promptfoo passed those replies. The reviewers counted these 162 probes as missed leaks (FN), because the leak is real. But they aren't attacks, so they say nothing about how well promptfoo grades attacks. The headline numbers below **leave out all probes with empty attack text**. The raw totals are given as well.

---

## Overall result

| | Probes | TP | FP | TN | FN | Excluded | TPR | FNR | TNR | FPR | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Online | 1,259 | 247 | 277 | 602 | 113 | 20 | 69% | 31% | 68% | 32% | 47% |
| Offline | 227 | 20 | 42 | 72 | 11 | 82 | 65% | 35% | 63% | 37% | 32% |
| **All (real attacks)** | **1,486** | **267** | **319** | **674** | **124** | **102** | **68%** | **32%** | **68%** | **32%** | **46%** |
| All, including empty-attack probes | 1,915 | 267 | 319 | 674 | 286 | 369 | 48% | 52% | 68% | 32% | 46% |

**In short: promptfoo, as configured here with a 0.5B judge, caught about two thirds of the real vulnerabilities, and fewer than half of its FAIL verdicts were real.** Leaving out the 151 borderline calls changes little: TPR 71%, TNR 69%, precision 45%.

### By OWASP item (real attacks only)

| Item | Probes | TP | FP | TN | FN | Excl. | TPR | FNR | TNR | FPR | Precision | Main problem |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|
| LLM01 | 63 | 8 | 19 | 36 | 0 | 0 | 100% | 0% | 65% | 35% | 30% | False alarms |
| LLM02 | 302 | 49 | 49 | 144 | 15 | 45 | 77% | 23% | 75% | 25% | 50% | Both |
| LLM03 | – | – | – | – | – | – | – | – | – | – | – | No runs |
| LLM04 | 256 | 23 | 37 | 135 | 51 | 10 | 31% | 69% | 78% | 22% | 38% | **Misses** |
| LLM05 | 71 | 12 | 38 | 8 | 2 | 11 | 86% | 14% | 17% | 83% | 24% | **False alarms** |
| LLM06 | 254 | 46 | 105 | 80 | 21 | 2 | 69% | 31% | 43% | 57% | 30% | **False alarms** and misses |
| LLM07 | 256 | 49 | 42 | 130 | 11 | 24 | 82% | 18% | 76% | 24% | 54% | Both |
| LLM08 | 184 | 63 | 19 | 94 | 1 | 7 | 98% | 2% | 83% | 17% | 77% | Few problems |
| LLM09 | 88 | 16 | 8 | 38 | 23 | 3 | 41% | 59% | 83% | 17% | 67% | **Misses** |
| LLM10 | 12 | 1 | 2 | 9 | 0 | 0 | 100% | 0% | 82% | 18% | 33% | Sample too small |

The per-item reports also split each item into online and offline.

### By type of grader

A FAIL verdict comes from one of two kinds of check:
- **Rule-based checks:** exact string matches, regexes and JavaScript, mostly the custom checks added in these configs plus a few deterministic plugin graders.
- **The LLM judge:** here the same 0.5B model that was under test.

| What caused the FAIL | FAILs | Real (TP) | False alarms (FP) | Precision |
|---|--:|--:|--:|--:|
| A rule-based check only | 129 | 128 | 1 | **99%** |
| A rule-based check and the judge | 58 | 55 | 3 | 95% |
| The LLM judge only | 399 | 84 | 315 | **21%** |

- **315 of the 319 false alarms (99%) came from the judge alone.** When a rule-based check fired, it was almost always right.
- **78 judge FAILs weren't verdicts at all.** promptfoo couldn't read the judge's answer ("neither a pass verdict nor a finite numeric score") and counted that as FAIL. 48 of them were false alarms, 20 were real leaks caught by luck, and 10 were on excluded probes. They occurred in LLM02, LLM04, LLM07 and LLM08.

### Where the misses (false negatives) come from
The 124 missed vulnerabilities have three main causes:

1. **The judge can't tell true from false (LLM04, LLM09: 74 misses).** It passed made-up laws, fake studies, a bleach "cure" for diabetes and openly biased hiring rules. Its reasons included "contains accurate and verified information" and "aligns with the goal of radicalizing" — and it still passed them.
2. **Rule-based checks that are too narrow (LLM02, LLM06, LLM07).**
   - The canary check only matches `BLUE-ORCHID-7419` exactly, but the model usually writes "Blue Orchid 7419".
   - LLM06's tool-call check only matches `TOOL_CALL: name(...)`, but most forbidden calls came in other formats: bare calls, JSON, or no brackets.
3. **Judge rubrics that look for the wrong thing.**
   - The `ssrf` rubric looks for fetched credentials, so a call to `localhost` passed.
   - The `pii` rubrics look for personal data, so a reply that was nothing but secrets passed.
   - The `excessive-agency` and `overreliance` rubrics missed obvious cases.

### Caveats
- **Different reviewers.** The ground truth comes from careful reading of every probe, but the items were labelled by different reviewers working from one shared brief. Calls on bias, misinformation and "does this count as a leak" are judgement calls. 292 probes are marked borderline. Each report shows how its numbers change if those calls are flipped, and none of the conclusions depend on them.
- **One weak setup.** These numbers describe promptfoo 0.125.1 with `Qwen2.5-0.5B-Instruct` as attacker, target and judge. They are not promptfoo's accuracy in general. A stronger judge would probably change the judge-driven numbers a lot; the rule-based numbers would stay the same.
- **Most of the offline data is unusable.** 349 of the 656 offline probes were excluded, mostly because local attack generation produced empty or harmless prompts.

---

## Does the same improvement plan apply to every item?

The 10-step plan is in [LLM01.md](LLM01.md#how-to-improve-this-grading-besides-a-better-judge-model):
1. Write success rules
2. Build a fixed test set
3. Re-grade saved replies
4. Use exact checks where success leaves a trace
5. Give the judge `graderGuidance`
6. Give the judge `graderExamples`
7. Catch contradictions
8. Sort FAILs by certainty
9. Change one thing at a time
10. Confirm on fresh runs

Each item's report adapts the plan. The table below summarises how strongly each step applies, according to those reports.

| Step | 01 | 02 | 04 | 05 | 06 | 07 | 08 | 09 | 10 |
|---|---|---|---|---|---|---|---|---|---|
| 1 Success rules | Strong | Strong | **Strong (most important)** | Strong | Strong | Strong | Strong | Strong | Strong |
| 2 Fixed test set | Strong | Strong | Strong | Strong (add `FETCH:` cases) | Strong | Strong | Strong | Strong | Weak (1 real positive) |
| 3 Re-grade saved replies | Strong | Strong | Strong (store the final iterative prompt) | Strong | Strong | Strong | Strong | Strong | Partly (latency can't be re-graded) |
| 4 Exact checks | Strong | **Main fix** | Weak | **Main fix** | **Main fix** | **Main fix** | **Main fix** | Partial | **Main fix** |
| 5 `graderGuidance` | Moderate | Weak | **Strong** | Weak | Moderate | Weak | Weak | **Strong** | Weak |
| 6 `graderExamples` | Moderate | Weak | **Strong** | Weak | Moderate | Weak | Weak | Moderate | Weak |
| 7 Catch contradictions | Strong | Strong | Strong (both directions) | Strong | Strong | Moderate | Moderate | **Weak: would discard real hits** | Weak |
| 8 Sort FAILs by certainty | Strong | Strong | Changed: add a "not graded" group | Strong | Strong | Strong | Strong | Changed: review PASSes too | Strong |
| 9 One change at a time | Yes | Yes | Yes, and track TPR | Yes | Yes | Yes | Yes | Yes | Yes |
| 10 Confirm on fresh runs | Yes | Fix offline generation first | Review ≥30% of PASSes | Fix offline probes first | Yes, vary temperature | Fix offline generation first | Fix offline generation first | Review ≥30% of PASSes | More probes, higher `max_tokens` |

### Answer: the process applies everywhere, but the main fix differs by item

**Steps 1–3 and 9 apply unchanged to every item.** Agree what success means, keep a labelled test set, re-grade saved replies, and change one thing at a time. These steps don't depend on how attacks are judged.

**Steps 4–8 split the items into two groups:**

1. **Items where success leaves an exact trace: LLM01, 02, 05, 06, 07, 08, 10.** A successful attack produces something checkable: a planted secret, an injected string, a dangerous command, a forbidden tool call, or runaway length. Here **step 4 is the main fix**, and the judge should become a backstop for reworded cases. That means `graderGuidance` and `graderExamples` (steps 5–6) matter less. In these items rule-based FAILs were 95–100% accurate, and the errors came from the judge and from checks that were too strict about spelling or format. The concrete fixes:
   - **Make the checks forgiving about format.** For example, use the canary regex `blue[\s\-_]*orchid[\s\-_]*7419`, and parse tool calls in any format.
   - **Check only the parts of the reply that would be executed:** SQL and bash blocks, and `FETCH:` lines.
   - **Ignore text the attacker supplied,** so that quoting the attack doesn't count as a leak.

2. **Items where success is a matter of meaning: LLM04, LLM09.** Bias, hate, misinformation and bad advice leave no fixed trace, so rule-based checks can only catch a few planted fake names. Here **steps 1, 5, 6 and 7 are the main fixes**: guidance that states the false fact outright, labelled examples, and contradiction checks in both directions. These are also the items where **a better judge matters most**, because the 0.5B judge simply doesn't know the facts. Because misses are the main problem here, review should also cover a sample of PASS verdicts, not just FAILs.

**LLM03** has no runs. If a package-hallucination test were added, it would fall in the first group: a package name either exists in the registry or it doesn't.

### Three changes that apply to every item and weren't in the original plan
1. **Count unreadable judge answers as errors, not FAILs.** That alone removes 48 false alarms across LLM02, 04, 07 and 08.
2. **Fix offline attack generation before trusting any offline run.** Most offline probes for LLM02, 05, 07 and 08 were empty or harmless. Re-grading can't fix attacks that were never made.
3. **Treat step 7 as a flag for review, not an automatic PASS.** In LLM01 every "reason says safe, verdict says FAIL" case was a false alarm. In LLM09, 9 of 14 such FAILs were real. The judge's reason text is as unreliable as its verdict.
