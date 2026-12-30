# LLM evaluation agent: start here

Written by hand, 2026-12-30. Proof of concept. This page sums up what the agent is and says which documents to read.

## What it is

An agent, run in Claude Code, that checks whether an app built on a language model is safe enough to release. It tests **one
app** (a chatbot, a document assistant), not a model on its own. It asks you questions, attacks the app, and writes a report.
**People make every decision.**

It has two parts. Both run from the `redteam_workflow` folder:

| Part | Question it answers | Start with | You get |
|---|---|---|---|
| **Security checks** | Can the app be attacked or misused? | `/owasp-llm-check` | A report on the ten OWASP risks for LLM apps, with the evidence |
| **Risk assessment** (LRC) | Given that, and the protections it has, should we release it? | `/lrc-assessment` | An evaluation page, an evidence page, and a signed decision |

The risk assessment uses the security checks as its evidence, and starts them itself when it needs them.

## How an assessment goes

| Step | What the agent does | What you do |
|---|---|---|
| 1. Describe | Works out what the app can do, from its code, documents or address | Confirm it |
| 2. Assess | Picks the risks that apply, and scores them | Agree the scores |
| 3. Build | Checks which protections exist | An engineer confirms |
| 4. Test | Plans the attacks, and gives you the command to run them | Approve the plan, start the run, review the flagged replies |
| 5. Decide | Drafts what could still go wrong, and a recommendation | Decide: approve, approve with conditions, or don't approve |

A step 0 comes first: checking the machine and choosing the app.

**The latest result:** ExampleCo, a sample chatbot with faults put in on purpose, on 29 December 2026. 933 tests gave 37
findings, 9 of them critical, and the decision was "do not approve".

**What you can say afterwards:** the app *was checked* against all ten OWASP items. Never that it passed, or is certified or secure.

## Which documents to read

**To understand and use the agent**

| Document | What it is for |
|---|---|
| [redteam_workflow/AGENT.md](redteam_workflow/AGENT.md) | Using the agent, step by step. **Read this first** |
| [redteam_workflow/README.md](redteam_workflow/README.md) | The security checks: what they need, how to run them without the agent, how to read the report |
| [lrc/README.md](lrc/README.md) | The risk assessment: its steps, who approves what, its files |
| [lrc/docs/app-a-walkthrough.html](lrc/docs/app-a-walkthrough.html) | A whole assessment of a made-up app, step by step (open in a browser) |
| [COVERAGE_CLAIM.md](redteam_workflow/COVERAGE_CLAIM.md) | What you may and may not claim afterwards |

**To see a real result:** the ExampleCo [evaluation](lrc/assessments/exampleco-2026-12-29/evaluation.html) and
[evidence](lrc/assessments/exampleco-2026-12-29/evidence.html) pages (open in a browser).

**To plan the work**

| Document | What it is for |
|---|---|
| [ROADMAP.md](ROADMAP.md) | What is left to do, in order, and the decisions made |
| [AGENT_TWEAKS.md](AGENT_TWEAKS.md) | Lessons from all the runs, and the changes to the agent |
| [tevv/DISCUSSION.md](tevv/DISCUSSION.md) | The planned performance side (see the note below) |

**To look something up**

| Document | What it is for |
|---|---|
| [README_DETAILED.md](redteam_workflow/README_DETAILED.md) | How the security checks work inside, and every setting |
| [COVERAGE.md](redteam_workflow/COVERAGE.md), [COVERAGE_GAPS.md](redteam_workflow/COVERAGE_GAPS.md) | Which tool tests which OWASP item, and what is missing |
| [ASSESSMENT_FORMAT.md](lrc/ASSESSMENT_FORMAT.md) | The files in a risk assessment |
| [containers/README.md](redteam_workflow/containers/README.md) | Installing the tools |

The files in `redteam_workflow/.claude/` are the agent's own instructions. You don't need to read them to use it.

## Side note: performance (TEVV)

The agent checks whether an app is **safe enough**. A planned third part, TEVV, would check whether it **does its job well
enough**: you set a target before the test, and each one is met or not met. Most decisions are made, nothing is built, and it is paused.

## History: kept as a record, not needed to use the agent

| Documents | Why they are history |
|---|---|
| [lrc/FRAMEWORK_PROPOSAL.md](lrc/FRAMEWORK_PROPOSAL.md) | The original design. Explains why it is built this way, but parts are out of date |
| [redteam_workflow/TOOL_MATRIX.md](redteam_workflow/TOOL_MATRIX.md) | An early comparison of tools. COVERAGE.md has replaced it |
| [redteam_workflow/agent-skill-draft.md](redteam_workflow/agent-skill-draft.md) | The first draft of the agent. AGENT.md has replaced it |
| `redteam_workflow/retrospectives/` | Plans and reviews from while it was being built |
| `promptfoo/` (READMEs, checklist, `grader_accuracy/`), `llm03 test/` | Trials of single tools, before the agent. The sample apps in `promptfoo/` are still in use |
| Older folders in `lrc/assessments/` and `redteam_workflow/targets/*/assessments/` | Earlier runs, each with its results. `exampleco-2026-12-21-agent` is still used by the tests |
