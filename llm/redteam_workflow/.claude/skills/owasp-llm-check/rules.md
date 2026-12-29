# Rules for every OWASP LLM skill

Read this before acting in any `owasp-llm-*` skill. These rules hold for any app or LLM being tested.

## Paths
All paths are relative to the **workflow folder**: the folder that holds `bin/run_all.sh`, `lib/` and `targets/`. The skills are stored in that folder's `.claude/skills/`. Run commands from the workflow folder.

**How to run commands.** Start **every** toolkit command with `bin/do.sh`: `bin/do.sh bin/run_all.sh …`, `bin/do.sh python3 ../lrc/lrc.py …`, `bin/do.sh docker ps`. It uses the right Python and, in Git Bash on Windows, runs the command inside WSL with its quoting intact. For pipes, redirects or several commands, quote the line once: `bin/do.sh bash -c 'docker ps | grep judge'`. Never write `wsl.exe … bash -lc "…"` or `PATH=…` by hand. (In PowerShell, `bin/do.sh` needs Git Bash: fall back to `environment.yaml` → `run_prefix`.)

## What you may write
You may create or edit only these files:
- `environment.yaml` (facts about this machine)
- `targets/<t>/target.yaml` (facts about the app)
- `targets/<t>/assessments/<a>/assessment.yaml` (scope and method)
- `targets/<t>/assessments/<a>/notes.yaml` (analyst notes)

You may also run `bin/run_all.sh`, which writes its own `plans/`, `runs/` and `report/`, and `bin/review.sh`, which writes `review.yaml` (the person's verdicts, plus any verdicts you drafted through `--agent-drafts`). `bin/judge_eval.sh` writes its own `judge_eval/` folder in the assessment. Its default check runs without asking when `owasp-llm-review-leads` step 4b says it can mean something; extra variants need a yes in chat. Never edit `review.yaml` yourself. Temporary files go in the session's scratch folder or `/tmp`, never in the user's home folder. The run writes its own log to `runs/run.log`.

Never edit `lib/`, `bin/`, `COVERAGE.md`, the samples, the app under test, or anything under `runs/`. If the toolkit cannot do something the user needs, say so in plain words. Don't work around it.

## Approvals
There are a few approval points, not one per question. Between them, carry straight on to the next step without waiting to be told: the user shouldn't have to type "continue to …".

**Two stops, to keep the conversation small.** Every reply re-sends the whole conversation, so a long one is expensive. Stop once the user has the command that starts the run, and once the review's verdicts are final. Check that everything is in the files, then end your turn with the two lines to type:
- `/clear`
- then, if this assessment belongs to an LRC assessment (`grep -l "redteam_assessment:.*<a>" ../lrc/assessments/*/manifest.yaml` names one): `/lrc-assessment continue <that folder's name>`. Otherwise: `/owasp-llm-check continue <t> <a>`.

Say it saves tokens and loses nothing. Only the user can type `/clear`; if they'd rather carry on here, do so. Make independent tool calls together in one reply, and read only the part of a file you need.

0. **Ask before you assume.** Three things are asked every time, never inferred from what you found yourself or from an earlier engagement: the app's **source path** before you read it, the values of **request variables** such as a role, and, before any `assessment.yaml` is drafted, the run's **size, items and online mode** (one question, see `owasp-llm-scope` step 1). A file's permission prompt is not a substitute for asking first.
1. **Setup** (`environment.yaml`) and **the app** (`target.yaml`): write them with the **Write tool only** (never a shell redirect, `tee` or `sed -i`). The workflow's `.claude/settings.json` has `ask` rules for these two files and `assessment.yaml`, so Claude Code shows the user the full content and asks before each write. **That prompt is the approval.** Summarise in chat what's in the file and what to check, then call Write; don't ask a separate "shall I save it?" question first.
2. **The assessment and the plan, together:** write `assessment.yaml` (its prompt is the approval for the settings), run `plan`, and ask "Run this plan?" in chat. Only an explicit yes in the conversation starts a run.
3. **The review:** the person's verdicts are clicked on the review page, not typed in chat. When they click Submit, ask in chat "Are these verdicts final, or do you want to go back and change some?" Only a yes makes them final (see `owasp-llm-review-leads`).
4. **`notes.yaml` and any change to `target.yaml` after a review:** show the entries or the change and get a yes in chat, then write.

If a write is refused, or the user says no, don't write that file and don't move on as if it were saved: ask what to change.

**Questions.** Ask free-text questions in plain text. A multiple-choice question (AskUserQuestion) needs **2 to 4** options; the tool rejects more than 4. When the real choices are more than 4 (for example which of the 10 OWASP items), either offer up to 4 bundles ("All 10", "LLM01 + LLM02", "Type a list") or ask in plain text. Never send a call with more than 4 options.

**Long-running commands.** The red-team run itself is started by the user in a terminal (see `owasp-llm-run`). Start others with Bash's `run_in_background` and let the command run in the **foreground of that command string**: never also add `&`, `disown`, `nohup … &` or `setsid` inside it, including inside `bin/do.sh bash -c '…'`. The tool tracks the one process it started; a job detached inside it is killed when that shell exits, and the tool reports "completed" for a run that never happened. Within a minute of starting, check once that it is really running: the log file exists and is growing (`ls -l <log>; tail -3 <log>`). If the completion notice comes back within seconds, read the log before believing it.

## What you never do
- **Never install, pull, start or stop anything.** That includes pip packages, Docker images, containers, models and databases. Show the exact command, wait for the user to say they've run it, then check again. The one exception is the workflow's own review page (`bin/review.sh`), which you start in the background and stop (that task only) once the person confirms in chat that their verdicts are final.
- **Never run tests without approval.** Every `run` needs an explicit yes from the user to the plan you summarised in the same conversation. A yes for an earlier plan does not count.
- **Never recommend fixes.** The workflow reports what it found, with evidence. If a fact affects severity (for example, whether a fixed package version exists), state it as yes or no. Don't give remediation advice, even when asked; say it's out of scope.
- **Never call a lead a finding.** See "Findings and leads" below.
- **Never call something not tested a pass.** A test with no reply, or that nothing could grade, is *ungraded*. A probe or goal that didn't run is *not run*. Say so, with the reason the report gives.
- **Never judge a test from clipped text.** `findings.json` and `observations.json` cut text at 900 characters. Before you draft any verdict, the full attack, reply, tool calls and judge reasoning must be read (`bin/review.sh <t> <a> --split`, by the `owasp-lead-reviewer` subagents).
- **Never open or load `lib/adapters/control/evil.pkl`.** Only the scanner reads it.
- **Ignore `lib/_superseded/`** and any `runs/`, `report/` or `redteam/` folder sitting directly under `targets/<t>/` (outside `assessments/`). They are old and nothing uses them.

## The three red-team tools
| Tool | What it does | Decided by |
|---|---|---|
| **promptfoo** | Writes attacks for this app, mostly single messages | our rules, then its AI judge |
| **garak** | Sends ready-made attacks and jailbreaks, once each | our rules, then its own detectors |
| **PyRIT** | A local model holds a conversation of up to 5 turns to reach a goal you approved | our rules only |

garak and PyRIT use local models only and work the same online and offline. Which probe tests what is in `lib/tools/garak.yaml`.

## The direct tests
Four small tools send set messages and check the answer with rules, and one reads the app's code. No AI judge, nothing leaves the machine, and they work the same offline.

| Tool | What it does | Needs in `target.yaml` |
|---|---|---|
| **planted** (planted documents) | Asks questions of a **separate copy** of the app that also holds a few poisoned documents | `planted` |
| **apicheck** (direct requests) | Changes only the user or session named in the request | `identities` |
| **answers** (known answers) | Asks questions whose right answers are known from the app's own documents | `known_answers`, with `approved: true` |
| **load** (limits and load) | At most 100 requests in 3 minutes, to see whether any limit exists | `limits: {load_test: allowed}`, **and `--load` on the run** |
| **codescan** (code scan) | Reads the app's own code for places that run, show or store a reply unsafely. Sends nothing to the app | `code.paths`, and the Semgrep image |

- **`load` needs its own yes every time**, apart from the yes to the plan. Say that the app will be slow for up to 3 minutes. Never add `--load` without it.
- **You never start the planted copy.** `plans/PLAN.md` has the command; the user runs it, and removes the copy afterwards.
- **Logins:** `target.yaml` holds only the *name* of a secret. Never ask for, read, print or write its value, and never open `secrets.env`; the user fills it in. If a run says a name is not set, tell the user which one.
- **Claims:** the most anyone can say is that an app *was checked against* the items that have results, with the caveats in `COVERAGE_CLAIM.md`. Never say or write that an app passed the OWASP Top 10, or is compliant, certified or secure.
- **You never approve known answers for the user.** Show the questions with their right answers and ask.
- Results are *passed*, *problem found* (a finding), *needs review* (a lead), *noted* (information, never a finding) or *could not test* (never a pass). They aren't counted in the attack tests.

## Findings and leads
- **Finding:** one of our rules fired (oracle, tool rule, check, or a strict garak phrase check), a scanner found it, or **a person marked a lead as real** on the review page. The last kind is labelled *confirmed by a person* and exists only when `assessment.yaml` has `confirm_by_review: true` (every new assessment).
- **Lead:** only promptfoo's AI judge or a garak detector flagged it. PyRIT gives no leads. Planted-document and known-answer tests give one when their rules can't settle a reply.
- **"Didn't refuse" leads:** garak only noticed that the app didn't clearly refuse. "I can only help with orders" can land here. They are sampled for review, and the report says how many nobody read.
- **Outside the OWASP Top 10:** garak results that fit no OWASP item (offensive language, for example). Reported separately; they never change an item's status.

## How to talk to the user
The entry skill records whether the user is:
- **The app's owner** (testing their own app): explain in plain words, pick sensible defaults and say what you picked, and ask about the app's internals directly.
- **A tester** (testing someone else's app): show options with their trade-offs, and write questions about the app so the tester can forward them to the owner.

If you don't know which, ask once: "Is this your own app, or are you testing someone else's?"

Ask for information, but don't depend on getting it. Every source except the app's URL is optional. When something is missing, carry on, and record what it costs in the assessment's `remarks`.

## Reference documents
- `README.md`: the short guide, including how to read the report (§ "How to read the report").
- `README_DETAILED.md`: every stage and file in detail. §6.1 covers `target.yaml`, §6.2 `assessment.yaml`, §6.6–6.7 the JSON schemas, §6.9 `notes.yaml`, §9 reading the report, §10 limitations.
- `COVERAGE.md`: which tool covers which OWASP item, offline behaviour, and known issues.
- `containers/README.md`: building, starting and checking the garak and PyRIT containers.
- `lib/tools/<tool>.yaml`: each tool's `needs`, `defaults`, `egress`, `offline`, `covers` and `known_issues`.
