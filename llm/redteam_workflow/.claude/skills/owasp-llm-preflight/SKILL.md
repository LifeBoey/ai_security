---
name: owasp-llm-preflight
description: Machine part of the OWASP LLM intake (U1). Detects the platform (Linux, WSL, macOS, Windows) and how to run commands on it, finds a Python environment with the workflow's libraries and ModelAudit, checks the promptfoo, garak and PyRIT containers and the attacker/judge model, asks online or offline, and writes environment.yaml. It installs nothing; it shows the commands for anything missing. Also has a quick re-check mode, used before every run.
---

# Setup check (U1: the machine)

Read `.claude/skills/owasp-llm-check/rules.md` first. In particular, **you install, pull and start nothing**.

This skill answers one question: can this machine run the workflow? The app under test and the attacker/judge model are assumed to be **already running**. You check that they are; you never bring them up.

The exact commands for each check, and what to show the user when a check fails, are in `.claude/skills/owasp-llm-preflight/checks.md`.

## Mode A: full setup (no `environment.yaml`, or the user says something changed)

### 1. Detect the platform first, without asking
Run the platform detection in `checks.md` before anything else. It tells you:
- `platform`: `linux`, `wsl`, `macos`, `windows-gitbash` or `windows-powershell`
- `run_prefix`: what every later command must be wrapped in. Empty on Linux, WSL and macOS. On Windows, Docker and the toolkit usually live inside WSL, so commands go through `wsl.exe` (see `checks.md`).

On Windows, tell the user once: "Everything here runs inside WSL. It's simpler to start Claude Code from a WSL terminal in the workflow folder; if you stay here, I'll route each command through `wsl.exe`." Then carry on either way. Only ask the user if detection is inconclusive.

Until `environment.yaml` is written, wrap **every** command (docker, Python, `bin/*`) in `run_prefix`. Afterwards use `bin/do.sh`, which reads it (`rules.md`).

### 2. Find the Python environment, and ask about it first
The workflow needs one Python environment with `yaml` and `huggingface_hub`. ModelAudit should be installed **in that same environment**, so scans and the workflow use one interpreter.

Search for candidates with the venv search in `checks.md` and show what each has, for example:

| Interpreter | yaml | huggingface_hub | modelaudit |
|---|---|---|---|
| `~/envs/sec/bin/python` | yes | yes | 0.2.59 |
| `/usr/bin/python3` | yes | yes | no |

Ask: "Which Python environment should run the workflow? I suggest `<the one with the most of the three>`." This is the first question, because the ModelAudit path follows from it: `<env>/bin/modelaudit`.

### 3. Ask the rest, in one message
Ask these together, each with a detected default. If `environment.yaml` exists, show its values as the defaults.

| # | Question | Detect a default by | Saved as |
|---|---|---|---|
| 1 | Is this machine **online or offline**? Offline means no internet at all, not even briefly. | the internet check | `network` |
| 2 | Which **Docker container runs promptfoo**? | `docker ps` for an image named `*promptfoo*` | `promptfoo.container` |
| 3 | Which containers run **garak** and **PyRIT**? | `docker ps` for images named `owasp-garak*` and `owasp-pyrit*` | `garak.container`, `pyrit.container` |
| 4 | Where is the **attacker/judge model**? Its OpenAI-compatible base URL **as seen from the promptfoo container**, its served model name, and a readable label | `docker exec <container> curl -s <url>/models` lists served names | `judge.apiBaseUrl`, `judge.id` (`openai:chat:<served name>`), `judge.label` |

You may ask questions 1–4 in the same message as the Python question. If the user doesn't know an answer, use the detected default and say so. Free-text questions go in plain text; a multiple-choice question needs at least two real options.

Don't ask about promptfoo's online mode here: it depends on the app, so `owasp-llm-scope` asks it for each assessment.

### 4. Smoke-test each answer
Run every check in `checks.md`. Read-only commands only. Report the results as one short table: check, result, and what to do if it failed.

For each failure:
- **Online machine:** show the exact install, pull or start command from `checks.md` for the user to run. Wait until they say it's done, then run that check again.
- **Offline machine:** don't suggest downloading anything. Report what's missing and what it means: which tool or item won't run.

A missing garak or PyRIT container is a gap, not a blocker: the other tools still run. The judge not answering is a blocker for promptfoo and PyRIT (PyRIT uses it as the attacker); garak doesn't need it. Tell the user plainly, and say what to check: is the container up, and is it on the same Docker network as promptfoo?

### 5. Record every caveat as a gap
Every check that failed, **or passed only with a workaround**, becomes one line under `gaps` with what it costs. Keep existing lines that a run added (they may be intermittent): a check that passes today doesn't prove they're gone, so leave them and mention them; remove one only when the user says it's fixed. Never leave `gaps: []` when a check needed a workaround. For example:
- "HTTPS works only without certificate checks (a TLS-intercepting proxy?): provenance and Trivy's database download will likely fail; promptfoo online mode may too."
- "Trivy not installed: no image or Dockerfile scans (LLM03)."

The scope skill copies these into the assessment's `remarks`, and the run skill warns about them before the run.

### 6. Write `environment.yaml`, and move straight on
Start from `environment_sample.yaml`. Always write `platform` and `run_prefix` as detected in step 1 (`run_prefix: ""` when
nothing needs wrapping): later skills and new sessions read them from here. Set `checked_at` to the current date and time. Give a short summary in chat (platform, Python, judge, network, gaps), then write the file with the Write tool. The permission prompt for that write is the user's approval (see `rules.md`, "Approvals").

**In the same message**, start the app questions from `owasp-llm-profile-target` step 1–2 (the target's name and the sources), so the user answers both at once. Then continue with that skill.

## Mode B: quick re-check (called by `owasp-llm-run` before every run)
If `platform` or `run_prefix` is missing from `environment.yaml`, detect them again and add them. Then run:

```bash
bin/do.sh bin/check_stack.sh <t> <a>
```

The direct tests use the promptfoo container; for `planted` it also checks the copy of the app. For each red-team tool in the assessment (promptfoo, garak, PyRIT) it checks the container and its version, and sends the app, and the judge where the tool uses it, one short message from that container (a container can be "healthy" in Docker and still not answer) and prints one line per check. A line marked DOWN carries its own fix: show it and stop. If everything passes, update `checked_at` (a value change in a file the user already approved; no new approval needed). `reset_url` isn't called here: the run calls it.

If garak is in the assessment, also check free memory (`free -m`): at least 2 GB should be available for its detector models. Less is a warning, not a stop.
