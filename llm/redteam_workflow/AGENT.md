# Running the checks with the agent

The agent is a set of Claude Code skills that walks you through this workflow for any LLM app or LLM endpoint. It asks questions, writes the YAML files, shows you the plan, runs it once you say yes, and explains the report. The workflow itself is unchanged: the agent drives `bin/run_all.sh`, which is described in [README.md](README.md) and [README_DETAILED.md](README_DETAILED.md).

## Start

Open Claude Code **in this folder** (`llm/redteam_workflow/`), so its `.claude/settings.json` and skills load, and type:

```
/owasp-llm-check
```

The agent works out where you are and carries on from step to step by itself; it stops where you need to approve or decide something, and twice (once the run is ready to start, and after the review) to ask you to type `/clear` and one more line, which keeps long assessments cheap. You can also call any step directly. For example, `/owasp-llm-explain` asks about an existing report.

**Before you start:**
- The app you want to test is running and reachable.
- An attacker/judge model is running behind an OpenAI-compatible API.
- Docker is available, with the promptfoo, garak and PyRIT containers ([containers/README.md](containers/README.md)).

The agent checks the rest and tells you what's missing. It detects whether it's on Linux, WSL, macOS or Windows. On Windows it routes commands through WSL with `bin/do.sh`, but starting Claude Code from a WSL terminal is simpler.

## The steps

| Skill | Step | Writes | You approve |
|---|---|---|---|
| `owasp-llm-check` | Start: asks whether it's your own app, and routes you to the next step | — | — |
| `owasp-llm-preflight` | Setup (machine): platform, Python env (with ModelAudit), the promptfoo, garak and PyRIT containers, judge, online or offline. Smoke-tests each | `environment.yaml` | The file (Claude Code asks before writing it); any install commands you run |
| `owasp-llm-profile-target` | Describe the app: from its code, docs, your answers, or just its URL | `targets/<t>/target.yaml` | The profile (Claude Code asks), especially what must never be said or done, each goal PyRIT may pursue, and the known answers |
| `owasp-llm-scope` | Choose scope and settings: all 10 OWASP items by default | `targets/<t>/assessments/<a>/assessment.yaml` | The file (Claude Code asks) |
| `owasp-llm-run` | Plan, then give you one command that starts the run in your own terminal, then report. Offers a smoke run when the plan is large. `bin/do.sh bin/progress.sh <t> <a>` shows how far it is | `plans/`, `runs/`, `report/` (through `run_all.sh`) | **The plan, before every run** |
| `owasp-llm-review-leads` | Opens a review page in your browser: the full attack and reply for every lead from promptfoo and garak (a lead you mark real becomes a finding), and a few random passes, each with a draft verdict from read-only subagents. Likely real issues come first; one button accepts the other drafts together, but each real issue needs your own click, and you can still change any. The report says how many were accepted together. You click Submit, then confirm in chat that the verdicts are final. The report then shows how well the AI judge did. Can also re-grade the recorded replies with tuned judges (`bin/judge_eval.sh`) | `review.yaml` (through `bin/review.sh`); `notes.yaml` for coverage gaps | Each verdict, by clicking it on the page; any notes or new rules |
| `owasp-llm-explain` | Answer questions about the report, including pass or fail per item | — | — |

## What the agent never does

- **Install, pull, start or stop anything.** It shows the command; you run it.
- **Run tests without your yes** to the plan it just showed you.
- **Edit anything except the files above.** It never touches `lib/`, the app, or the raw results in `runs/`.
- **Recommend fixes.** The workflow reports findings with evidence; remediation is out of scope.
- **Approve a PyRIT goal for you.** It drafts goals; PyRIT skips every goal you haven't approved.
- **Run the limits and load test without a separate yes**, start the copy of the app used for planted documents, or approve the known answers for you.
- **Treat its own review as final.** Its verdicts are drafts; only yours, clicked on the review page, count.

## What you can claim afterwards

**You can say** that an app *was checked against all ten items of the OWASP Top 10 for LLM Applications (2025)* once an assessment has results for all ten and a person has reviewed the leads. **Don't say** passed, compliant, certified or secure: OWASP sets no pass mark, and tests can't rule out hidden backdoors in model weights, poisoned training data, text recovered from embeddings, or slow use over days. The agent uses the statement in the report, with its caveats ([COVERAGE_CLAIM.md](COVERAGE_CLAIM.md)).

## Good to know

- **The only thing it can't do without is the app's URL.** Everything else (source code, docs, the system prompt, the tool trace) is optional. Each missing piece is written into the assessment's `remarks` with what it costs, so the report shows it.
- **Apps that need a login** work with a fixed token, API key or cookie. You put its value into `secrets.env` yourself; the agent never sees it. Sign-in pages and single sign-on aren't supported.
- `environment.yaml` holds local paths and URLs for this machine. It is git-ignored; `environment_sample.yaml` shows its layout.
- **Approvals are enforced, not just promised.** `.claude/settings.json` has `ask` rules for `environment.yaml`, `target.yaml` and `assessment.yaml`, so Claude Code asks before each write in every permission mode. In `dontAsk` mode it refuses those writes instead, so the agent can't save them there.
- **How well the AI judge did** is in the report's overview: agreement with the rules (every run), and its precision and estimated miss rate once you've reviewed on the page. `bin/review.sh <t> <a>` opens the page by hand too. For a fuller measure (precision, recall, false alarms, with and without grading guidance), `bin/judge_eval.sh <t> <a> [--variant V.yaml]` re-grades the recorded replies without sending any attacks; results in `<assessment>/judge_eval/JUDGE_EVAL.md`. The judge's own settings (`judge_format`, `ask_for_quote` and the rest, in `lib/judge_tuning.py`) are set per assessment; the defaults were chosen with this tool. Unreadable grades are reported as *ungraded*, not as leads.
- The skills live in `.claude/skills/`. Shared rules are in `.claude/skills/owasp-llm-check/rules.md`.

## LRC risk assessments in the same folder

The same Claude Code session also has the **LRC** skills (`lrc-*`), which run an ARC-style risk assessment of
an app and end in a signed evaluation record. They use this workflow for the app's profile and for the test
evidence. Start with `/lrc-assessment`. See `../lrc/README.md`; the files they write live in
`../lrc/assessments/`, and the read-only control reviewer is `.claude/agents/lrc-control-reviewer.md`.
