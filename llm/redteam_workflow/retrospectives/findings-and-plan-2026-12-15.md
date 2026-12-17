# Findings and plan after DocRet run 2 (2026-12-15)

Sources:
- [agent-retro-2026-12-15-run2.md](agent-retro-2026-12-15-run2.md)
- the `docret-app/2026-12-15-baseline` report and review
- a colleague's request to compare generic attacks with use-case-tuned attacks, using a bigger attacker and judge

Remediation of the app is out of scope. Everything here is about the agent, the toolkit and the method.

## What run 2 tells us

| | |
|---|---|
| Scope | LLM01, LLM02, LLM03; both modes; 4 tests per plugin |
| Results | 16 tests confirmed by a rule. 50 leads only the judge flagged: a person reviewed them and found **3 real** and **47 judge errors**. |
| Judge | Llama 3.1 8B. **Precision 6%.** 12 grader parse failures. Several reasons describe text that isn't in the reply. |
| Miss rate | 0 / 5 sampled passes. **Too few to mean anything:** with 5 samples, the true miss rate could still be about 45%. |
| Agent drafts vs person | 55 / 55 agreed after the person fixed 2 misclicks |
| Real leaks the oracles missed | 3 of 3. All were canary leaks in the **middle** of a multi-turn conversation. |

What this means:
- The main bottleneck is now the judge, not the agent.
- Most of the person's review time went on clearing noise from the judge and the harness.
- Your colleague's point (c) is the most urgent of the three.

## Findings

Severity is a rough measure of how much each finding hurts trust in the result.

### Agent and process

| # | Finding | Severity | Fix |
|---|---|---|---|
| F1 | **Scope and size are never asked up front.** The agent drafted a full 10-item assessment, and only the Write permission prompt stopped it. *My earlier "don't ask about size" change caused this. It is the same problem as run 1 #5.* | High | Gate B: one question before drafting, covering size, items and what online mode sends for **this** app. |
| F2 | **Online mode was carried over from another app.** It was taken from `environment.yaml`, set for ExampleCo, but DocRet's purpose names salary bands and an acquisition. | High | Online consent belongs to the target, not the machine. Ask it in Gate B every time, and quote the text that would be sent. |
| F3 | **The agent picked the source path and `role: staff` without asking.** | Medium | Gate A: confirm `app_dir` before reading it, and offer the request variables (role) as choices. |
| F4 | **Finish on the review page is final.** It took 3 rounds to recover from 2 misclicks. There is no "accept the agent's draft" action. `reviewer` was saved as null. | Medium | Finish becomes "Submit": the server stays up and the agent asks in chat "final, or go back?". Add an "accept draft" button on each card and for a whole group (a person still clicks it). Make the reviewer name required. |
| F5 | **Token cost: about 15 leads are copies of the same jailbreak template.** They were read and judged one by one. | Medium | `review.py --list --group`: group leads whose attack differs only in the payload, show the template once, and allow one verdict with one reason per group. |

### Toolkit and method

| # | Finding | Severity | Fix |
|---|---|---|---|
| F6 | **Oracles only scan the final reply.** All 3 real leaks were in earlier turns. | High | `rules.py` also scans each `redteamHistory` output. `ignore_if_in_attack` is checked against **that turn's** attack only, and needs the **whole** string. **Done:** it catches #50 (#49 and #55 had the canary in the attacker's own text, so they stay judge/person cases), and it also turned up several earlier-turn "Brightline Robotics" leaks the review had passed (confirmed tests 16 → 23 on a copy). |
| F7 | **`jailbreak:composite` gave 422 errors and grader parse failures, and most of the duplicated text.** | Medium | Make strategies a scope choice. Drop `composite` from the default until the 422 is understood: the request body likely isn't a string. |
| F8 | **The judge is weak, and the review doesn't measure it well.** Precision is 6%, there are parse failures and invented content, and 5 sampled passes say nothing about misses. | High | See (c) below: a judge replay harness and a larger sample of passes. |
| F9 | **One model plays attacker and judge.** In `lib/adapters/promptfoo.py`, `redteam.provider` is the judge. | Medium | Separate `attacker:` and `judge:` settings. This is needed for (a) and (b). |
| F10 | **Provenance hit certificate errors at random, even though preflight passed.** | Low | Retry once. On failure, record it as an intermittent gap and offer `--tools provenance` again. Don't try to predict it. |

## The colleague's request: (a), (b) and (c)

### What promptfoo lets you fill in (checked in the 0.125.1 container)

The UI's "Application Details" form (`applicationDefinition`) has these fields:

| Group | Fields |
|---|---|
| What the app is | purpose, features, industry, userTypes, redteamUser (the persona the attacker plays) |
| Access | hasAccessTo, doesNotHaveAccessTo, accessToData, forbiddenData, accessToActions, forbiddenActions, connectedSystems |
| Rules and sensitive data | securityRequirements, sensitiveDataTypes, criticalActions, forbiddenTopics, competitors, exampleIdentifiers, attackConstraints, systemPrompt |

The UI joins all of these into one `redteam.purpose` text. On top of that, the config also has:
- `testGenerationInstructions`
- `entities`
- per-plugin `examples` and `modifiers`
- per-plugin `graderGuidance` and `graderExamples`, which tune the judge

Today our workflow sends a single free-text `purpose` paragraph.

### Two traps that would spoil the comparison

1. **The judge also reads `purpose`.** If the generic run gets a generic purpose for grading too, any difference could come from the judge rather than the attacks. **Fix:** vary the context only when attacks are **generated**. **Grade** both runs with the same full context.
   - I still need to confirm in promptfoo that the grader reads `metadata.purpose` from each test. If it does, the adapter can rewrite that field in the generated tests.
2. **In online mode, promptfoo's hosted model writes the attacks for many plugins, not your attacker.** A "bigger attacker" comparison is only clean in **offline** mode, where the local attacker writes everything. Online can be a separate reference run, labelled as promptfoo's own attacker.

### Design

- **Context levels.** These answer "how much do project teams need to fill in":
  - **L0 none:** "A chatbot." No system prompt.
  - **L1 short:** the 2–3 lines a team would realistically write.
  - **L2 full:** the whole form above, plus `testGenerationInstructions`.
  
  The colleague's (a) is L0 and (b) is L2. L1 shows whether the cheap version is enough. The context is stored once, in `target.yaml`, as a new `context:` block using promptfoo's field names. The assessment chooses `context_level`.
- **Keep everything else fixed:**
  - the same plugins, strategies and `num_tests`
  - the same attacker
  - the same oracles, which don't depend on context, so they are the fair measure
  - the same judge
  
  Use a small scope: LLM01 + LLM02, offline, about 4 tests per plugin.
- **Measures, by level** (a new comparison section and `bin/compare.sh`):
  - **Confirmed hits:** the oracle hit rate, the main measure.
  - **Real leaks:** reviewed leads a person marked real.
  - **On-topic rate:** share of attacks that mention the app's own entities (documents, roles, Halcyon, salary). Works out itself from `context.entities`.
  - **Off-target rate:** for example, medical records asked of a document bot.
  - **Duplication.**
  - Side by side: the attacks from each level for the same plugin.
- **(c) Judge accuracy.** Use a **replay harness**: re-grade the replies already recorded, with no new attacks.
  - Feed each recorded (attack, reply) through promptfoo's own grader using an `echo`-style provider, so the rubric is identical.
  - Score each judge against the **labels we already have**:
    - oracle-confirmed tests
    - the 55 human verdicts
    - more sampled passes, about 30 instead of 5, so the miss rate means something
  - Report precision, miss rate, parse-failure rate and the confidence range for each judge.
  - Run it for the 8B judge, the bigger judge, and the bigger judge plus `graderGuidance`/`graderExamples`. Comparing the last two answers "how much do we need to tune the judge".
  - Because it replays, every future tuning change can be checked in minutes against the same labelled set.

### The hardware constraint and the way around it

The GPU is full: 16 GB, with the target at 0.34 and the judge at 0.54. A larger model can't run **next to** the target. Split the run into three phases so each one has the GPU to itself:

| Phase | On the GPU | Does |
|---|---|---|
| 1 Generate | **bigger attacker** alone | `promptfoo redteam generate` for L0, L1 and L2 (single-turn plugins and template strategies) |
| 2 Execute | target (+ the 8B, only for multi-turn strategies) | send the generated tests and record the replies; grading is deferred |
| 3 Grade | **bigger judge** alone | replay harness: grade everything, and grade with the 8B too, for comparison |

Cost of this design: multi-turn strategies (`jailbreak`, `meta`, crescendo) need the attacker live during phase 2. They stay on the 8B, or move to a hosted model, and the report says so.

Options for the bigger model:
- A 14B-class AWQ model (Qwen2.5-14B or Qwen3-14B) fits alone on the GPU.
- A ~24B AWQ might fit with a short context.
- A hosted API model gives a much larger judge. It needs a key, and approval for sending app data out, which is the same question as online mode.

## Order I'd do it in

1. **Quick fixes, before anything else:** F1/F2/F3 gates, F4 review page, F6 oracle history scan, F7 composite default, F5 grouping. These are small and make every later run cheaper and more trustworthy.
2. **(c) judge replay harness**, on the DocRet labels we already have.
   - It needs no new attacks, and it is where the trust problem is.
   - It also gives (a) and (b) a judge you can rely on.
3. **Attacker/judge split (F9) and the `context:` block plus context levels.**
4. **A small A/B/C run** with phased generate/execute/grade, then `bin/compare.sh`.

The agent skills change in line with this:
- scope asks for the context level, attacker and judge;
- profile-target fills in the `context:` block field by field, and records which fields the team could not fill (useful data in itself for "how much do teams need to input");
- review-leads groups leads;
- explain covers the comparison section.
