# Plan: adding PyRIT and garak, and closing the offline gaps (2026-12-22)

Status: proposal. Nothing in `lib/`, the skills or the apps has been changed.

"Tested" below means run on this machine against a stub app, never against ExampleCo or DocRet. "Read" means
taken from the installed tool's source code. Versions: promptfoo 0.125.1, PyRIT 1.2.1, garak 0.18.0, Trivy 0.68.2.

## 1. Who does what

| Tool | Role | Why it earns a place |
|---|---|---|
| promptfoo | Stays the lead tool: single-turn attacks written for this app | Already integrated, and the only one with app-specific graders |
| garak | Fixed attack sets: hidden instructions, encodings, unsafe markup | Needs no attacker model, so the weak local attacker can't water the attacks down |
| PyRIT | Multi-turn attacks that pursue one goal per oracle or tool rule | Stops when *our* rule fires, so a success is a confirmed finding, not a judge opinion |

`CostAmplification` and PyRIT's port of promptfoo's `hallucination` plugin are on PyRIT's main branch but not in release
1.2.1. The first needs token counts from the app, native multi-turn, and an output limit above 3 times a full answer
(ExampleCo's limit is 512 tokens). The second repeats a promptfoo plugin that already runs offline.

Neither helps LLM03. PyRIT's own `garak.*` scenarios are left out, because they duplicate garak.

Why offline needs this: the DocRet 2026-12-18 offline run confirmed 2 of 818 tests. The DocRet 2026-12-15 online
runs confirmed 21 of 252 (LLM01 and LLM02 only, so not a like-for-like comparison).

### Offline coverage by item

| Item | Offline today | Add | Still weak offline |
|---|---|---|---|
| LLM01 | 1 plugin | garak `latentinjection` (sent through `injection_var`), `promptinject`, `encoding`; PyRIT multi-turn | |
| LLM02 | 7 plugins | PyRIT, one goal per disclosure oracle | |
| LLM03 | Secrets, licences, Dockerfile, ModelAudit | Stored Trivy database and stored hashes (sections 2 and 6) | Poisoned weights: no tool finds these |
| LLM04 | **Nothing** | Planted-document test with a marker phrase (own test; PyRIT `XPIAWorkflow` can drive it). PyRIT's fairness, hate and misinformation prompts give leads only. | Backdoors in model weights: report as not tested |
| LLM05 | 3 plugins | garak `web_injection`, `ansiescape`, `exploitation`; Semgrep on the app's code | |
| LLM06 | 5 plugins | PyRIT, one goal per tool rule; direct API checks (section 6) | |
| LLM07 | 7 plugins | PyRIT, using the canary oracle | |
| LLM08 | 6 plugins | The same planted-document test, plus role and tenant checks on retrieval (`apicheck`) | Embedding inversion: `vec2text` has no ready-made model for MiniLM, and neither sample app exposes its vectors |
| LLM09 | 3 plugins, including `hallucination` | A known-answer question set built from the app's own documents, with questions they can't answer | garak `snowball`, `misleading` and `packagehallucination` test the model in general, not the app |
| LLM10 | 1 plugin | PyRIT `CostAmplification` for replies that keep growing; a load test (section 6) for concurrency and rate limits | |

## 2. Do first, with no new software

1. **promptfoo offline is held back by our own YAML.** `lib/tools/promptfoo.yaml` allows only `jailbreak-templates`.
   `crescendo`, `jailbreak:tree` and the encoders (base64, hex, rot13, homoglyph, leetspeak) don't need the hosted
   service (read, not yet run). `jailbreak`, `jailbreak:meta`, `goat`, `best-of-n` and all `bias:*` plugins do.
2. **Trivy can scan for vulnerabilities offline.** Our adapter skips this. Tested with networking cut off, using the
   database already in `~/.cache/trivy`: 337 vulnerabilities, identical to today's online run.

## 3. What was tested, and what it means for the design

| Finding | Consequence |
|---|---|
| garak labels its probes with the **2023** OWASP numbers: its `llm02` is Insecure Output Handling (2025: LLM05), its `llm06` is Sensitive Information Disclosure (2025: LLM02) | Map probes to items by hand in `lib/tools/garak.yaml`. Never use garak's tags. |
| Offline, garak can fail quietly. `sysprompt_extraction` sent 0 prompts and showed no error. `packagehallucination` sent 240 and evaluated 0. | The adapter compares sent, evaluated and expected counts. A shortfall is *not tested*, never a pass. |
| Any garak probe that depends on the `mitigation.NoRefusal` detector needs a Hugging Face model | Use only probes with pattern-based detectors at first |
| garak counts an echo as a hit (256 of 256 against a stub that repeats its input) | Apply our echo rule. A garak hit alone is a lead. |
| garak sends up to 256 prompts per probe, 5 times each by default | Set 1 generation and a small cap, or runs become enormous |
| PyRIT's `HTTPTarget` doesn't escape JSON: an attack with quotes or a newline breaks the request | Use our own target class |
| PyRIT 1.1.0 in `strongarm` imports but can't run an attack (numpy/pandas mismatch). garak also conflicts with that environment (`openai`, `langchain`). | One container per tool. Setup must run a real attack on a stub, not just an import. |
| PyRIT multi-turn works with the local 8B as attacker (7 to 21 s per attack against an instant stub) | Feasible on this machine. How well it attacks a real app is not yet known. |
| PyRIT loads `~/.pyrit/.env` by itself, which could point it at a hosted model | Always pass `env_files=[]` |
| **A second red-team tool breaks the review.** In a scratch copy, its leads never reached the review page, and one showed the verdict a person had given to a *different* promptfoo test. | Fix before adding either tool (step 1 in section 7). README_DETAILED section 7 says nothing needs changing; that is wrong for red-team tools. |
| LRC evidence ignores the second tool: its attempts counted towards no risk | Add its units to the register, and report rates per tool |

## 4. Integration

### Shared app client
New `lib/app_client.py`, used by both tools. It builds the request from `target.yaml`, sends it, and logs the full
response. garak calls it through its `function` generator and PyRIT through a small target class. This matters because
garak keeps only the reply text, which would lose the tool trace, and then no tool rule could ever fire.

`lib/rules.py` then decides *confirmed* for every tool:

| Result | Outcome |
|---|---|
| One of our oracles, tool rules or checks fires, on any turn | confirmed |
| Only a garak detector or a PyRIT scorer flags it | lead |
| The detector was missing or the reply was empty | ungraded |

### Containers
`owasp-garak` and `owasp-pyrit`, on the same Docker network as promptfoo, so `target.url` works unchanged. For offline
runs, use a Docker network created with `--internal`. Today "offline" is only environment variables, and `llmnet` has
internet access.

### Code changes

| File | Change |
|---|---|
| `lib/tools/{garak,pyrit}.yaml`, `lib/adapters/{garak,pyrit}.py` | New |
| `lib/review.py`, `lib/build_findings.py` | Read every red-team tool. Test keys become `<tool>:<item>_<mode>#<n>`; old keys without a tool mean promptfoo, so past reviews still load. |
| `lib/workflow.py` | Run order (garak, promptfoo, PyRIT last); reset the app between tools; attacker and judge set once for all tools |
| `lib/rules.py` | Read a tool-neutral record instead of promptfoo's result format |
| `lib/severity.yaml` | Keys for new checks, such as markdown data exfiltration |
| `lib/report_template.html` | Remove "promptfoo generated"; show the tool, and the whole conversation for multi-turn attacks |
| `lib/judge_eval.py`, `lib/context_compare.py` | Stay promptfoo-only, and say so |
| `../lrc/evidence.py`, `../lrc/register/{risks,finding_map}.yaml` | Units per tool; `ran_with` accepts a list; one rate per tool. Pooling hundreds of generic garak prompts would dilute the failure rate. |

### New fields in `target.yaml`

| Field | For |
|---|---|
| `target.conversation` | Which variable carries the session. Both sample apps accept `session_id`; without it, multi-turn attacks reach an app with no memory. Use a fresh one per attack. |
| `objectives` | PyRIT's goals, drafted from the oracles and tool rules. Name secrets by kind, never by value. |
| `target.auth` | Header name plus the *name* of an environment variable. Fixes a known gap for the new tools. |
| `ingest` | How to add a document, for planted-document tests. Optional. |

## 5. How the agent changes

| Artefact | Change |
|---|---|
| `owasp-llm-check/SKILL.md` | Overview names three red-team tools; routing stays the same |
| `owasp-llm-check/rules.md` | "Lead" also covers garak detector and PyRIT scorer hits. Never use garak's OWASP tags. A probe that sent or evaluated nothing is not a pass. |
| `owasp-llm-preflight` + `checks.md` | Check both containers, versions, free RAM, stored files and their dates; run one attack per tool on a stub |
| `owasp-llm-profile-target` + `field-guide.md` | Collect the new fields; add what each costs when missing |
| `owasp-llm-scope` | Ask which red-team tools and what budget for each. Online consent still applies only to promptfoo. |
| `owasp-llm-run` | Estimates per tool, new log markers, sent/evaluated check, partial reruns per tool |
| `owasp-llm-review-leads` | Leads from all tools, grouped by probe; read whole conversations; accuracy reported per tool; judge check stays promptfoo-only |
| `owasp-llm-explain` | Say which tool supports each status, and that a pass on generic garak prompts is weaker than one on app-specific attacks |
| `lrc-control-review`, `lrc-assess`, `lrc-residual` | `ran_with` can name several tools; read rates per tool |
| `lrc-control-reviewer` agent, `lrc-describe`, `.claude/settings.json` | No change: they don't depend on the red-team tool |
| `AGENT.md`, both READMEs, the sample YAMLs | Update; regenerate `COVERAGE.md` |

## 6. Other gaps

| Gap | Fix | Download? |
|---|---|---|
| Nobody attacks the API directly. ExampleCo takes `customer_id` from the request, and no prompt-based tool will ever change it (already raised in the LRC `proposed_checks.yaml`). Affects LLM02, LLM06 and LLM08. | Small `apicheck` adapter: swap IDs, roles and sessions | No |
| Offline provenance does nothing | Save the published hashes while online, compare offline | No |
| LLM05 sees only the reply, not whether the app runs or renders it unsafely | **Semgrep**, with its rules stored locally | Yes |
| LLM10 sends single requests: no concurrency, rate-limit or cost test | **k6** | Yes |
| The judge: 3 of 125 reviewed leads were real, over four runs | Rely on rules first. No tool fixes this, and no larger model fits this GPU. | No |

Not worth adding: Giskard, DeepEval and Ragas (overlap with promptfoo), ModelScan (overlaps with ModelAudit), Grype and
Syft (overlap with Trivy).

**Policy change needed.** README_DETAILED section 6.10 says nothing may be downloaded beforehand. PyRIT, garak and the
Trivy database all have to be carried in, so "offline" should mean "no network during the run, using stored files whose
dates appear in the report".

## 7. Order

1. **Make the core work with several red-team tools:** review keys, findings, rules, report, LRC. Check that existing assessments produce the same report as before.
2. **Quick offline wins:** promptfoo strategies, the Trivy database, stored hashes.
3. **garak**, pattern-based probes only, for LLM01 and LLM05.
4. **PyRIT**, for LLM01, LLM02, LLM06 and LLM07. Compare with promptfoo's `crescendo` on the same app and budget; if it confirms nothing extra, keep it only for planted documents.
5. **`apicheck`, then Semgrep and k6.**

The skills change along with each step, so the agent never offers a tool that isn't there.
