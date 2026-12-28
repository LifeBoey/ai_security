---
name: owasp-llm-check
description: Entry point for testing an LLM or LLM-based app against the OWASP Top 10 for LLM Applications (2025) with this workflow. Use when the user wants to security-test, red-team or assess an LLM, chatbot or agent, set up the checks, run them, or understand a report. Works out where the user is and hands over to the right owasp-llm-* skill.
---

# OWASP LLM check: start here

Read `.claude/skills/owasp-llm-check/rules.md` first. Its rules apply to every step.

This workflow tests **one LLM application** (or a bare LLM behind an HTTP endpoint) against the OWASP Top 10 for LLM Applications (2025), and writes one report with evidence. It does not recommend fixes.

## 1. Check the modality
Only **LLM** applications are covered: chatbots, assistants, RAG apps, tool-using agents, and LLM endpoints. If the user wants to test another kind of model (an image classifier, a speech model, a classical ML model), or wants a multi-agent-specific framework, say this workflow doesn't cover it yet and stop.

## 2. Find out who the user is
Ask once: "Is this your own app, or are you testing someone else's?" Remember the answer for the rest of the conversation, and adjust how you talk as `rules.md` describes.

## 3. Work out where they are
Check these in order. The first one that isn't done yet is the next step.

| Check | If not done | Next skill |
|---|---|---|
| `environment.yaml` exists, and its checks passed recently (or the user confirms nothing has changed) | The machine hasn't been set up or checked | `owasp-llm-preflight` |
| `targets/<t>/target.yaml` exists for the app the user means (list `targets/*/target.yaml` and ask which, or whether it's a new app) | The app hasn't been described | `owasp-llm-profile-target` |
| `targets/<t>/assessments/<a>/assessment.yaml` exists for this engagement (list them; a new engagement gets a new one) | Scope and method not chosen | `owasp-llm-scope` |
| `targets/<t>/assessments/<a>/report/findings.json` exists | Not run yet | `owasp-llm-run` |
| The report has leads (`totals.judge_only_tests` > 0) and `findings.json` → `judge.review.leads.reviewed` is less than `total` | The judge's calls haven't been reviewed by a person | `owasp-llm-review-leads` |
| Everything above is done | — | `owasp-llm-explain` for questions about the results |

**"continue <t> <a>"** means a fresh conversation picking up that assessment: check only the last three rows for it, and go straight to the skill they name, without the overview.

If the user asks for a specific step ("just explain this report", "rerun LLM06"), go straight there. Still check that the step's inputs exist.

## 4. Give the overview (first time only)
For a new user, describe the whole flow in a few lines before starting:
1. **Setup check:** the tools, the attacker/judge model, online or offline.
2. **Describe the app:** where it is, what it's for, what it must never say or do, and what it's built from.
3. **Choose scope and settings:** all 10 OWASP items by default.
4. **Approve the plan, then run.** Nothing runs without your yes. A full run can take hours; a smoke run is offered when the plan is large.
5. **Review the leads** on a page in your browser: the full attack and reply for every lead from promptfoo and garak, plus a few random judge passes. A lead you mark as real becomes a finding.
6. **Read the report.**

You approve each settings file as it's written (Claude Code asks), and every run. Otherwise the steps follow on from each other by themselves.

Then go straight on to the next skill; don't wait to be told to continue.
