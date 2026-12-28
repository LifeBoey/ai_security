---
name: owasp-llm-run
description: Plans, gets approval for, runs and reports one OWASP LLM assessment with bin/run_all.sh. Shows a short summary of PLAN.md and runs nothing without an explicit yes; runs in the background, reruns only failed items or tools, and rebuilds the report. Use when an assessment.yaml exists and the user wants to run it, rerun part of it, or rebuild its report.
---

# Plan and run

Read `.claude/skills/owasp-llm-check/rules.md` first. **Nothing runs without an explicit yes to the plan you showed in this conversation.**

```bash
bin/do.sh bin/run_all.sh <t> <a> <plan|run|report> [options]
```

Options apply to that invocation only:
- `--items llm01 llm06`: narrow the scope
- `--tools promptfoo garak pyrit trivy`: run only these tools
- `--modes online offline`: promptfoo modes
- `--offline`: treat the network as offline this time
- `--load`: also run the limits and load test. Only after its own yes (step 2)
- `--with-optional`: also scan images marked optional
- `--yes`: skip the confirmation prompt

Choices that should last belong in `assessment.yaml`, so the report reflects them.

**If a run was already started** (you arrive in a fresh conversation, or `runs/run.log` exists): run `bin/do.sh bin/progress.sh <t> <a>`. Finished: go to step 4. Still going: say how far it is and that `bin/do.sh bin/progress.sh <t> <a>` shows it in their terminal, for free. Stopped: read the end of `runs/run.log`.

## 1. Quick re-check
If the assessment lists `planted`, run `plan` (step 2) first: it writes the planted documents and the command that starts the copy of the app. Give the user that command from `plans/PLAN.md`, wait until they say it runs, then do this check.

Run `bin/do.sh bin/check_stack.sh <t> <a>` (mode B of `owasp-llm-preflight`). If a line says DOWN, show the user that line and its fix, and stop. Don't investigate further yourself unless they ask: reading container logs here is slow and expensive.

## 2. Plan
Run `plan`. It writes `plans/PLAN.md` and `plans/plan.json` and runs nothing. Summarise it in about six lines:
- Network, and the items in scope. Name any item marked **no enabled tool covers this item**.
- For each tool: what runs, and roughly how many tests (`tests_estimate` in `plan.json`).
- For promptfoo, the attack-context level and seed if set (in its summary line); for `compare`, the tests per level and every `comparison:` warning from the skipped list.
- For garak, the probes and attacks; for PyRIT, the goals, the number of conversations and the attacker model.
- For the direct tests: how many planted-document questions, request checks and known answers, and which folders the code scan reads. Known answers without approval are skipped: offer to show them for approval.
- Everything skipped, and why. For garak, give the 51 probes that never run as one line.
- The **questions for the app's owner** that are still open, in one line, with an offer to list them. They don't hold up the run.
- **Data leaving this machine.**
- Temporary disk needed.
- Rough duration, as an estimate: a few seconds per promptfoo or garak test at `max_concurrency` 4, and up to a minute per PyRIT conversation. A full online assessment can take hours.
- **Known problems from setup:** each line of `environment.yaml` → `gaps` that touches a tool in this plan, for example "Provenance will likely fail: HTTPS works only without certificate checks."

**Large plans.** The size was already asked in `owasp-llm-scope`. If the user chose standard and the total red-team test count is over about 100, add one line offering a smoke run, with its own estimate: "This is N tests, roughly H hours. A smoke run (all the same items; `num_tests`, `per_probe` and `attacks_per_goal` set to 1) would be about N/num_tests tests, roughly M minutes." Keep every item in scope for the smoke run; only those three sizes change. Small plans get no such line.

Then ask: "Run this plan?" (or, for a large plan, "Run the full plan, or the smoke run?"). Wait for a clear answer. If the user picks the smoke run, set the three sizes to 1 in `assessment.yaml` (one Write, with its prompt), plan again and ask again briefly. Other changes also belong in `assessment.yaml` or in this run's options; after a change, plan again and ask again.

**The limits and load test is a separate question.** If the assessment lists `load` and `target.yaml` allows it, ask after the plan is approved: "Also run the limits and load test? It sends at most 100 requests in at most 3 minutes, up to 16 at once, and the app will be slow meanwhile." Only a yes to this question adds `--load`. Anyone else using the app or its model should know first. Without it the plan lists the test as skipped, and the report says LLM10 wasn't tested this way.

## 3. Hand over the start command, and stop
On a yes, give the user this one line for a terminal, in its own block, with the real names:

```bash
cd <workflow folder> && bin/do.sh bin/run_all.sh <t> <a> run --yes [options]
```

Use the folder path of their own shell (`/y/…` or `//wsl.localhost/…` in Git Bash, `/home/…` in WSL). Say:
- roughly how long it takes, and that the terminal must stay open;
- `bin/do.sh bin/progress.sh <t> <a>`, in a second terminal, shows how far it is. Asking Claude costs tokens each time;
- before the attacks start, the run checks the containers again. If one is down it stops there and prints what to run.

Then **stop** (`rules.md`, "Two stops"): give the two lines to type once the run says it has finished. The plan they approved is in `plans/PLAN.md`, so a fresh conversation doesn't need this one.

**If they ask you to start it instead**, run the same command with `run_in_background`, check once after a minute that `runs/run.log` is growing, and say that closing or clearing this conversation can kill the run. Don't poll.

Good to know when reading `runs/run.log`: garak prints `  [12/174] <probe>: 4 sent, 4 graded, 1 flagged` and PyRIT `  [2/14] <goal> / <attack>`. `!! <tool> failed` means that tool stopped; what it had finished is kept.

## 4. When it ends
The workflow builds the report at the end, even if some tools failed. Read the end of `runs/run.log` and report:
- Tools that failed (the `Errors:` block at the end), and promptfoo runs that didn't complete. The run's `.log` in `runs/promptfoo/` usually says why.
- Direct tests that could not be carried out (`direct_tests` in `findings.json`, result `ungraded`), with the reason. If no planted document was ever retrieved, the copy was probably not started with this plan's command.
- If the planted copy ran, give the user its remove command from `plans/PLAN.md`.
- garak probes and PyRIT goals that didn't run or weren't graded, from `not_run` and the counts in `findings.json`. These are *not tested*, never passes.
- Plugins that generated no tests: `Failed to generate tests for …` in the logs, also listed as `generation_failed` in `findings.json`.
- The headline from `report/REPORT.md`: tests run, confirmed findings by severity, and each item's status.
- Where the report is: `targets/<t>/assessments/<a>/report/index.html`.

**Machine gaps go back into `environment.yaml`.** For each failure, decide whether it belongs to the machine rather than this run: certificate or TLS errors, no internet, a missing or broken tool, a Docker or container problem, a full disk. If it does and `environment.yaml` → `gaps` doesn't already say so, propose the line in the same message as the run summary, for example: "provenance: Hugging Face certificate verification failed during the run (CERTIFICATE_VERIFY_FAILED) although setup passed; intermittent, provenance may fail." Mark it **intermittent** when setup's check had passed. Write it with the Write tool (its prompt is the approval), keeping every other line. If a gap already listed did **not** occur this time and its tool ran cleanly, say so and offer to mark it "not seen on <date>"; remove a gap only when the user says it's fixed. One-off failures (a timeout in one promptfoo run, a plugin that generated no tests) stay in this run's report, not in `environment.yaml`.

**Partial reruns.** For anything that failed, offer to rerun only that part, for example `run --yes --items llm06 --tools promptfoo --modes offline`. A rerun is a new run, so show its plan and get a new yes first, then hand over its command as in step 3. A rerun overwrites only that item's and mode's files. `--tools garak` or `--tools pyrit` with `--items` works the same way; with `--items`, garak leaves out the probes outside the OWASP Top 10. A person's verdict on a test that changed is dropped, because it was about the old reply.

**Rebuilding only the report** (after editing `notes.yaml`, or adding an oracle or tool rule to `target.yaml`): run `report`. It doesn't attack the app, so it needs no approval. It re-checks the existing results against the current rules, so a new oracle can confirm earlier replies without re-testing.

## 5. Next, without waiting to be told
If the report has leads from any tool (`totals.judge_only_tests` > 0) or judge passes to spot-check, go straight on to `owasp-llm-review-leads`. Otherwise go straight on to `owasp-llm-explain` and give its short summary.
