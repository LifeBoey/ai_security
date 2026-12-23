---
name: owasp-llm-run
description: Plans, gets approval for, runs and reports one OWASP LLM assessment with bin/run_all.sh. Shows a short summary of PLAN.md and runs nothing without an explicit yes; runs in the background, reruns only failed items or tools, and rebuilds the report. Use when an assessment.yaml exists and the user wants to run it, rerun part of it, or rebuild its report.
---

# Plan and run

Read `.claude/skills/owasp-llm-check/rules.md` first. **Nothing runs without an explicit yes to the plan you showed in this conversation.**

Every command runs from the workflow folder, using the Python from `environment.yaml` (`python`). Put its folder first on `PATH`, because `bin/run_all.sh` calls `python3`:

```bash
PATH="$(dirname <python>):$PATH" bin/run_all.sh <t> <a> <plan|run|report> [options]
```

If `environment.yaml` has a `run_prefix`, wrap the whole command in it (`rules.md`).

Options apply to that invocation only:
- `--items llm01 llm06`: narrow the scope
- `--tools promptfoo garak pyrit trivy`: run only these tools
- `--modes online offline`: promptfoo modes
- `--offline`: treat the network as offline this time
- `--with-optional`: also scan images marked optional
- `--yes`: skip the confirmation prompt

Choices that should last belong in `assessment.yaml`, so the report reflects them.

## 1. Quick re-check
Run `owasp-llm-preflight` in mode B, the quick re-check. If anything is down, stop and tell the user.

## 2. Plan
Run `plan`. It writes `plans/PLAN.md` and `plans/plan.json` and runs nothing. Summarise it in about six lines:
- Network, and the items in scope. Name any item marked **no enabled tool covers this item**.
- For each tool: what runs, and roughly how many tests (`tests_estimate` in `plan.json`).
- For promptfoo, the attack-context level and seed if set (in its summary line); for `compare`, the tests per level and every `comparison:` warning from the skipped list.
- For garak, the probes and attacks; for PyRIT, the goals, the number of conversations and the attacker model.
- Everything skipped, and why. For garak, give the 49 probes that never run as one line.
- **Data leaving this machine.**
- Temporary disk needed.
- Rough duration, as an estimate: a few seconds per promptfoo or garak test at `max_concurrency` 4, and up to a minute per PyRIT conversation. A full online assessment can take hours.
- **Known problems from setup:** each line of `environment.yaml` → `gaps` that touches a tool in this plan, for example "Provenance will likely fail: HTTPS works only without certificate checks."

**Large plans.** The size was already asked in `owasp-llm-scope`. If the user chose standard and the total red-team test count is over about 100, add one line offering a smoke run, with its own estimate: "This is N tests, roughly H hours. A smoke run (all the same items; `num_tests`, `per_probe` and `attacks_per_goal` set to 1) would be about N/num_tests tests, roughly M minutes." Keep every item in scope for the smoke run; only those three sizes change. Small plans get no such line.

Then ask: "Run this plan?" (or, for a large plan, "Run the full plan, or the smoke run?"). Wait for a clear answer. If the user picks the smoke run, set the three sizes to 1 in `assessment.yaml` (one Write, with its prompt), plan again and ask again briefly. Other changes also belong in `assessment.yaml` or in this run's options; after a change, plan again and ask again.

## 3. Run
On a yes, start the run **in the background** (Bash with `run_in_background`). Log to a temporary file outside the workflow folder:

```bash
PATH="$(dirname <python>):$PATH" bin/run_all.sh <t> <a> run --yes [options] > <tmp>/<a>-run.log 2>&1
```
With a `run_prefix`, wrap exactly that, still in the foreground: `<run_prefix> "PATH=… bin/run_all.sh … > <tmp>/<a>-run.log 2>&1"`. No `&`, `disown` or `nohup` anywhere in it (`rules.md`, "Long-running commands").

About a minute after starting, check once that the log exists and has grown (`ls -l` and `tail -3` on it). If it's empty or the task already reports done, read the log and say what happened; don't report a run that didn't start.

Tell the user it has started, where the log is, and that they can leave it running. You'll be told when it finishes. Don't poll it in a loop.

If the user asks how it's going, read the end of the log and list `runs/<tool>/`. The log marks each part:
- `##### <tool>`: that tool has started
- `=== promptfoo <item>_<mode>`: that promptfoo run has started
- `-> runs/promptfoo/<item>_<mode>.json`: that run is done
- `!! did not complete`: that run failed
- `  [12/176] <probe>: 4 sent, 4 graded, 1 flagged`: garak's progress; PyRIT prints `[2/14] <goal> / <attack>`
- `!! <tool> failed`: that tool stopped; what it had finished is kept

## 4. When it ends
The workflow builds the report at the end, even if some tools failed. Read the log and report:
- Tools that failed (the `Errors:` block at the end), and promptfoo runs that didn't complete. The run's `.log` in `runs/promptfoo/` usually says why.
- garak probes and PyRIT goals that didn't run or weren't graded, from `not_run` and the counts in `findings.json`. These are *not tested*, never passes.
- Plugins that generated no tests: `Failed to generate tests for …` in the logs, also listed as `generation_failed` in `findings.json`.
- The headline from `report/REPORT.md`: tests run, confirmed findings by severity, and each item's status.
- Where the report is: `targets/<t>/assessments/<a>/report/index.html`.

**Machine gaps go back into `environment.yaml`.** For each failure, decide whether it belongs to the machine rather than this run: certificate or TLS errors, no internet, a missing or broken tool, a Docker or container problem, a full disk. If it does and `environment.yaml` → `gaps` doesn't already say so, propose the line in the same message as the run summary, for example: "provenance: Hugging Face certificate verification failed during the run (CERTIFICATE_VERIFY_FAILED) although setup passed; intermittent, provenance may fail." Mark it **intermittent** when setup's check had passed. Write it with the Write tool (its prompt is the approval), keeping every other line. If a gap already listed did **not** occur this time and its tool ran cleanly, say so and offer to mark it "not seen on <date>"; remove a gap only when the user says it's fixed. One-off failures (a timeout in one promptfoo run, a plugin that generated no tests) stay in this run's report, not in `environment.yaml`.

**Partial reruns.** For anything that failed, offer to rerun only that part, for example `run --yes --items llm06 --tools promptfoo --modes offline`. A rerun is a new run, so show its plan and get a new yes first. A rerun overwrites only that item's and mode's files. `--tools garak` or `--tools pyrit` with `--items` works the same way; with `--items`, garak leaves out the probes outside the OWASP Top 10. A person's verdict on a test that changed is dropped, because it was about the old reply.

**Rebuilding only the report** (after editing `notes.yaml`, or adding an oracle or tool rule to `target.yaml`): run `report`. It doesn't attack the app, so it needs no approval. It re-checks the existing results against the current rules, so a new oracle can confirm earlier replies without re-testing.

## 5. Next, without waiting to be told
If the report has leads from any tool (`totals.judge_only_tests` > 0) or judge passes to spot-check, go straight on to `owasp-llm-review-leads`. Otherwise go straight on to `owasp-llm-explain` and give its short summary.
