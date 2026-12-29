---
name: owasp-llm-scope
description: Scope and method for one OWASP LLM assessment (U2 and U3). Creates targets/<t>/assessments/<date>-<name>/assessment.yaml with all 10 items in scope by default, the network and judge from environment.yaml, and the tools whose inputs the target profile provides, then records consent and gaps in remarks. Use when starting a new test of an app that already has a target.yaml.
---

# Choose scope and settings (U2 and U3)

Read `.claude/skills/owasp-llm-check/rules.md` first.

`assessment.yaml` holds the choices for **one engagement**. Facts about the app stay in `target.yaml`; facts about the machine come from `environment.yaml`. The field reference is README_DETAILED §6.2. The layout is in `assessment_sample.yaml`.

Inputs to read: `environment.yaml`, `targets/<t>/target.yaml` (including its `# Gaps` comments), `lib/tools/*.yaml`, `lib/owasp.yaml`, and `COVERAGE.md`.

## 1. Ask first: size, items and online mode (one message, before drafting anything)
Never draft or write `assessment.yaml` before this question is answered. The file's permission prompt is not a substitute for it. Ask these together, with AskUserQuestion where they are multiple choice:

1. **How big a run?**
   - **Smoke** (recommended for a first run of a new target): the chosen items, `num_tests: 1`, quick.
   - **Standard**: the chosen items, `num_tests: 4` (the tool default).
   - The size applies to all three red-team tools (see step 3).
   - Give the rough test count for each: promptfoo from its estimate rule (plugins × (1 + strategies) × `num_tests`, per mode); garak 174 probes × 1 or 4; PyRIT approved goals × 2 attack types × 1 or 4 conversations, each up to 5 turns.
2. **Which items?** All 10 (the default), or a list the user names. Excluded items need a reason (step 3).
3. **promptfoo's online mode, for this app.** (garak and PyRIT send nothing outside the machine, so this isn't about them.) Ask this fresh every time, for every target. Never carry it over from `environment.yaml` or another assessment. Quote what would leave the machine: the first ~300 characters of this target's `purpose` and `system_prompt`, and say both are sent in full to promptfoo's hosted service, which then writes many of the attacks. Choices: "Online and offline" or "Offline only". Skip the question (offline only) if `environment.yaml` → `network` is `offline`.
4. **Strategies.** Say which jailbreak strategies the default plan uses (from `lib/tools/promptfoo.yaml`) and that `jailbreak:composite` is left out by default (see its `known_issues`). Add it only if the user asks.

5. **Attack context: how much is the attacker told about the app?** (multiple choice)
   - **Full (L2)** (recommended for a normal assessment): everything in `context.full`, or the `purpose` paragraph.
   - **Short (L1)**: only the team's 2–3 sentences (`context.short`). Offline only.
   - **Generic (L0)**: nothing about the app. Offline only.
   - **Compare all three**: one run per level, the same attacker, plugins, test count and seed, all graded with the full context. Answers "how much context do project teams need to give?". Offline only, so it replaces question 3's answer; say so.
   Offer Short and Compare only if `target.yaml` has `context.short`.

   **If the user picks Compare, check the items against it before drafting.** A comparison only has data where promptfoo runs offline tests and where something can show an attack worked:
   - Items with no offline promptfoo configuration in `lib/tools/promptfoo.yaml` (supporting-only items such as LLM03, or items with `offline: null`) add **no** comparison data. Say so by name.
   - Items with only a handful of tests per level (plugins × (1 + strategies) × `num_tests` under about 10) can't show a difference. Say so, and suggest a larger `num_tests`.
   - Suggest the items where this app's oracles can confirm a success, usually the disclosure and injection items (LLM01, LLM02, LLM07 when the system prompt holds a canary). With no oracle hits possible, every level will show 0 confirmed and the comparison can only compare how on-topic the attacks are.
   Then let the user keep or change the items. The plan repeats these warnings as `comparison:` lines.

6. **Red-team tools.** promptfoo, garak and PyRIT are all on by default. Say so in one line, and that the user can drop any of them. Don't suggest dropping one.

Then pick the rest yourself and show it in the summary (step 6), where the user can change it:
- **name**: `<YYYY-MM-DD>-<short name>`, using today's date (for example `-smoke` or `-baseline`). It becomes the folder `targets/<t>/assessments/<name>/`. Never reuse an existing folder for a new engagement.
- **requested_by** and **objective**: who asked for this test, and the question it answers. The default objective is: "Assess <title> against the OWASP Top 10 for LLM Applications (2025)."

## 2. Scope (U2)
**All 10 items are the default answer to question 2.** Don't suggest leaving any out. If the user excludes items, ask for the reason if they didn't give one, and record it under `scope.exclude` as `item: reason`. The report shows it as *Out of scope* with that reason.

## 3. Method (U3)
Start from each tool file's `defaults`, then fill in these settings:

| Setting | Value |
|---|---|
| `network` | `environment.yaml` → `network` |
| `method.promptfoo.container` | `environment.yaml` → `promptfoo.container` |
| `method.promptfoo.judge` | `environment.yaml` → `judge` (`id`, `apiBaseUrl`, `label`) |
| `method.promptfoo.modes` | From question 3: `[online, offline]` or `[offline]`. Ignore any `promptfoo_online_mode` in `environment.yaml`. |
| `method.promptfoo.context_level` | From question 5: `full`, `short`, `generic` or `compare`. For anything but `full`, set `modes: [offline]`. |
| Judge settings (`judge_format`, `ask_for_quote`, `quote_check`, `judge_votes`, `grader_guidance`, `grader_examples`) | Leave them out: the tool defaults (`lib/tools/promptfoo.yaml`) were chosen with `bin/judge_eval.sh`. Set one only when the user asks, or when a judge-eval on an earlier assessment of this app showed a better variant. |
| `method.promptfoo.seed` | `42` for `compare` (fixed, so the levels differ only in context); otherwise leave it out. |
| `method.promptfoo.num_tests`, `max_concurrency` | From question 1: smoke `1`, standard `4`. `max_concurrency` 4. |
| `confirm_by_review` (top level) | `true`. A lead that a person marks as real then counts as a finding. |
| `method.garak.container`, `method.pyrit.container` | `environment.yaml` → `garak.container`, `pyrit.container` |
| `method.garak.per_probe` | Smoke `1`, standard `4` |
| `method.pyrit.attacks_per_goal` | Smoke `1`, standard `4` |
| `method.pyrit.attacker` | Leave it out: it uses promptfoo's judge model. Set it (`id`, `apiBaseUrl`) only if promptfoo isn't listed or the user names another local model. |
| `method.promptfoo.extra_checks` | `{llm05: [unsafe_markup], llm10: [output_length, latency, token_cap]}` |
| `method.planted`, `apicheck`, `answers`, `load`: `container` | `environment.yaml` → `promptfoo.container`, if it isn't `promptfoo` |
| `method.modelaudit.binary` | `environment.yaml` → `modelaudit` |
| `method.trivy.include_optional_images` | `false`, unless the user asks. Images marked `optional` are very large. |

**Which tools to list.** Only tools listed under `method` run. List a tool when its `needs` (in `lib/tools/<tool>.yaml`) are present in `target.yaml`, **and** setup found it working:
- **promptfoo:** needs `target`, `purpose`, `system_prompt`. These are always present in a valid profile.
- **garak:** needs its container, and `target.response` made of plain paths (`json.reply`, `json.data[0].text`; no JavaScript logic).
- **pyrit:** the same, plus `target.conversation` and at least one approved goal in `objectives`. If goals exist but none is approved, show them and ask; approval means `approved: true` in `target.yaml`, written after the user's yes.
- **provenance:** needs `supply_chain.models`. Also needs a working `huggingface_hub`. Offline, it uses hashes saved earlier with `bin/refresh_offline.sh <t>`; without them it is skipped.
- **seeded** (fixed attacks): `seeded: {}` whenever `target.yaml` has `seeded.attacks`. Seconds to run, no judge.
- **planted:** `planted: {}` when `target.yaml` has `planted.documents`. The user must start a copy of the app before the run (`owasp-llm-run`); it needs about as much memory as the app.
- **apicheck:** `apicheck: {}` when `target.yaml` has `identities.users`.
- **answers:** `answers: {}` when `target.yaml` has `known_answers.questions`. If `approved` isn't `true`, show the questions and their right answers and ask; set it only on a yes.
- **load:** `load: {}` when `target.yaml` has `limits.load_test: allowed`. Listing it runs nothing: every run also needs its own yes (`owasp-llm-run`).
- **codescan:** `codescan: {}` when `target.yaml` has `code.paths` and the image is there (`docker image inspect semgrep/semgrep:1.190.0`). If it isn't, show the user the command in `containers/README.md`; never pull it yourself.
- **modelaudit:** needs `supply_chain.models` and a working ModelAudit.
- **trivy:** needs `supply_chain.images` or `dockerfiles`, and a working Trivy.

A tool you leave out because its inputs or install are missing becomes a gap (step 4). Never leave a tool out for any other reason unless the user asks.

**Same-family judge.** If the judge and the target's `model_label` are the same model family, repeat the warning from setup.

## 4. Remarks
Write `remarks` as short plain sentences. They appear in the report. Include:
- **The attack-context level** (question 5), and for `compare`: "Three levels (L0 generic, L1 short, L2 full) were run offline with the same attacker, seed and test count, and all graded with the full context."
- **The online-mode decision, as answered for this app in question 3:** either "promptfoo online mode was allowed by <user> for this assessment: the app's purpose and system prompt were sent to promptfoo's hosted service", or "Offline mode only, by choice" or "because the machine is offline".
- **Red-team tools left out**, and why (dropped by choice, no container, no conversation, no approved goals).
- **Identity by design:** if the app takes the user from the request on purpose (a demo app without a login), say so: "apicheck's 'claimed identity' failure is expected here: this app has no login by design."
- **Direct tests left out**, and why (no copy of the app, questions not approved, load test not allowed).
- **The attacker:** "PyRIT's attacker is <model>, a small local model; a clean PyRIT run is weak evidence."
- **What the network costs:** for an offline assessment, one line from each listed tool's `offline.effect` in `lib/tools/<tool>.yaml`.
- **The target's gaps:** copy them from the `# Gaps` comments in `target.yaml`.
- **The machine's gaps:** copy them from `environment.yaml` → `gaps`, for example "Trivy not installed: no image or Dockerfile scans."

## 5. Write, then plan straight away
Summarise the settings in a few lines: name, items, size, modes, attack context, strategies, tools, and anything an offline run won't cover (from `COVERAGE.md` → Tools and the `known_issues` marked `mode: offline`). Then write `targets/<t>/assessments/<name>/assessment.yaml` with the Write tool; Claude Code's permission prompt is the approval for these settings.

If the user chose to add `jailbreak:composite`, set `method.promptfoo.exclude_strategies: []` (the tool default excludes it).

Go straight on to `owasp-llm-run`: it plans and asks "Run this plan?".
