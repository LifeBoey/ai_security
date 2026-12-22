---
name: lrc-describe
description: LRC phase 1 (ARC Step 1, identify capabilities). Maps an LLM app to the register's 12 capabilities from its target profile, its code if given, and the person's answers, and writes capabilities.yaml with evidence or a reason for each and a source (agent or human). Asks only what it can't tell; the system owner approves. Use after LRC intake, or when an app's capabilities change.
---

# Describe: identify capabilities (ARC Step 1)

Read `.claude/skills/lrc-assessment/rules.md` first.

Inputs: `manifest.yaml` (code: full / partial / none, `app_dir`), `targets/<t>/target.yaml`, the register's
`elements.yaml` (`python3 ../lrc/lrc.py elements` prints every definition), the app's code if given, and the
person's answers. Output: `capabilities.yaml` (format in `ASSESSMENT_FORMAT.md`).

Components LCMP-01 to LCMP-03 (the model, the prompt and the app around it) always apply; don't ask about them.

## 1. Work out what you can
For each capability LCAP-01 to LCAP-12, read its definition and `detected_by` in `elements.yaml`; that field
says where the evidence usually is (a `target.yaml` field, a kind of code). Look there first:
- **From `target.yaml`:** `response.retrieved_docs` (retrieval), `injection_var` (untrusted content),
  `response.tool_calls` and the tool rules (tools), `supply_chain.models` (self-hosted weights).
- **From code** (only if `code` is full or partial, and only within `app_dir`): tool definitions and what they
  write, how identity reaches the app, session storage, how the reply is returned, training scripts.

ARC's rules for deciding:
- **Present** needs evidence: a file and line, or a profile field. Record who provides it (`provided_by`) and
  whether a human approves before it acts (`human_approval`).
- **If unsure, include it**: mark it `borderline`, with what you found. Borderline capabilities count as present
  in Step 2, and a combination risk with a borderline leg becomes "possible" and must be settled there.
- **Ruled out** needs a reason ("no tool writes anything", "hosted model, no weights").
- A capability someone else provides (a vendor's tool, the platform's memory) still counts.

## 2. Ask about the rest
Group what you couldn't settle into **one** message, in plain words, not capability IDs alone:
- **With code:** only the open ones, usually who can reach the app (LCAP-11) and how replies are shown.
- **LCAP-05 is two questions; ask or answer both.** (a) Is the reply rendered anywhere as HTML or Markdown, or only
  shown as plain text? (b) Does anything the model writes, **including tool arguments**, go into another system: a
  database query, a URL or host, a file path, an email, a template? Answer (b) from the tool code when you have it.
  If either is yes, LCAP-05 is present. "Replies are plain text" settles only (a), so never rule LCAP-05 out on it.
- **Without code:** ask about every capability, in three groups across up to three messages:
  1. What the app works with: documents it searches, content users or others supply, personal or confidential
     data, different users seeing different data.
  2. What it does: tools or systems it calls, whether any change something (refunds, records, messages),
     memory across chats.
  3. Where it runs and how it's built: whose model (hosted API or own weights), any training or fine-tuning,
     who can reach it, whether it writes code for users, how replies are shown.

An answer from the person is `source: human`; record their words in `evidence`. Code or profile evidence is
`source: agent`.

## 3. Write and get approval
Write `capabilities.yaml` as a draft: all 12 capabilities in order, and the `system_overview` block (purpose
and users, deployment context, architecture, actions that happen without a human). Owner stays empty.

Then show the person a short table (capability, present / no / borderline, evidence or reason, source) and point
out the judgement calls: each borderline, and any capability ruled out mainly on their word. Ask the system owner
to approve. On a yes, set the review block (rules.md). If they change something, edit, then ask again.

Run `python3 ../lrc/lrc.py check-assessment <folder>` and fix any capabilities error before moving on.

Go straight on to `lrc-assess`.
