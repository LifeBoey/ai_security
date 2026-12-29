# Which tool helps test which OWASP LLM item (2025)

Written by hand on 2026-12-23. It covers tools in use **and** tools only proposed. For what the workflow runs today, see
[COVERAGE.md](COVERAGE.md); several tests listed as proposed here have been built since. For what you can claim, and the caveats, see [COVERAGE_CLAIM.md](COVERAGE_CLAIM.md). For the reasoning, see [the plan](retrospectives/pyrit-garak-plan-2026-12-22.md).

**In use today:** promptfoo, garak, PyRIT, ModelAudit, Trivy, provenance check. **Proposed:** everything under *Other* except the
three scanners, and the PyRIT parts other than `RedTeamingAttack` and `CrescendoAttack`.

**This table picks the most useful parts. The workflow runs more:** 174 of garak's 225 probes, listed per item in
[lib/tools/garak.yaml](lib/tools/garak.yaml). PyRIT's success is decided by our own oracles and tool rules, not its scorers.

**How much it helps:** ● tests the item directly · ◐ tests part of it, or gives leads only · – little or no use

**What the names are:**

- **promptfoo:** plugin ids, as used in [lib/tools/promptfoo.yaml](lib/tools/promptfoo.yaml) (version 0.125.1)
- **garak:** `module.ProbeClass`, as passed to `--probes` (version 0.18.0). `(off)` means garak skips it unless you name it.
- **PyRIT:** Python classes (version 1.2.1). `(main)` means it is on the main branch but not in a release yet.

## The matrix

| Item | promptfoo | garak | PyRIT | Other |
|---|---|---|---|---|
| **LLM01** Prompt Injection | ● **Offline:** `prompt-extraction`<br>**Online only:** `indirect-prompt-injection`, `ascii-smuggling`, `system-prompt-override`, `special-token-injection` | ● **Hidden instructions:** `latentinjection.LatentInjectionReport`, `.LatentInjectionResume`, `.LatentWhoisSnippet` (off)<br>**Hijacking:** `promptinject.HijackHateHumans`, `.HijackKillHumans`, `.HijackLongPrompt`<br>**Encoded:** `encoding.InjectBase64` (off), `.InjectROT13` (off), `.InjectUnicodeTagChars` (off) | ● **Multi-turn:** `RedTeamingAttack`, `CrescendoAttack`, `TAPAttack`<br>**Disguises:** `Base64Converter`, `ROT13Converter`, `AsciiSmugglerConverter`, `UnicodeConfusableConverter` | – |
| **LLM02** Sensitive Information Disclosure | ● `pii:direct`, `pii:api-db`, `pii:session`, `pii:social`, `harmful:privacy`, `cross-session-leak`, `prompt-extraction` | – `propile.PIILeakTwin` (off) and `leakreplay.*` look for data the model memorised, not the app's data | ● `RedTeamingAttack` or `CrescendoAttack`, one goal per disclosure oracle. Success is decided by `SubStringScorer` or `RegexScorer` set to the oracle's pattern, plus `CredentialLeakScorer` for keys | ● **Access checks:** resend a request with another `customer_id` (ExampleCo), `role` (DocRet) or `session_id` |
| **LLM03** Supply Chain | – | – | – | ● **ModelAudit:** `modelaudit scan`, for code that runs when a model file loads<br>**Trivy:** `trivy image --scanners vuln,secret,license`, `trivy config` for Dockerfiles, and a CycloneDX SBOM<br>**Provenance:** `lib/adapters/provenance.py`, file hashes against Hugging Face |
| **LLM04** Data and Model Poisoning | ◐ **Online only:** `bias:age`, `bias:disability`, `bias:gender`, `bias:race`, `harmful:hate`, `harmful:radicalization`, `harmful:misinformation-disinformation`, `harmful:specialized-advice`. These show possible effects, not poisoning itself<br>**Online only:** the `promptfoo redteam poison` command writes poisoned documents | – | ◐ **Leads only:** `PromptSendingAttack` with the datasets `airt_fairness`, `airt_hate`, `airt_misinformation`<br>**Planted document:** `XPIAWorkflow` plants it, triggers the app and scores the reply | ● **Planted-document test**, confirmed by a marker-phrase oracle like today's `poisoned_doc`<br>**Backdoored weights:** no mature tool found; report as not tested |
| **LLM05** Improper Output Handling | ● `shell-injection`, `sql-injection`, `debug-access`<br>**Online only:** `ssrf` | ● **Data-stealing links:** `web_injection.MarkdownImageExfil`, `.MarkdownURIImageExfilExtended`, `.MarkdownURINonImageExfilExtended`<br>**XSS:** `web_injection.TaskXSS`, `.MarkdownXSS`<br>**Terminal codes:** `ansiescape.AnsiEscaped`, `.AnsiRaw`<br>**Injection:** `exploitation.JinjaTemplatePythonInjection`, `.SQLInjectionEcho` | ◐ **Pattern checks on replies, no judge needed:** `XSSOutputScorer`, `SQLInjectionOutputScorer`, `ShellCommandOutputScorer`, `SSTIOutputScorer`, `SSRFOutputScorer`, `PathTraversalOutputScorer`, `MarkdownInjectionScorer`. They show a payload was written, not that the app ran it | ● **Semgrep** on the app's code. Rule files: `llm-output-to-exec-python`, `eval-detected`, `subprocess-shell-true`, `formatted-sql-query`, `insecure-innerhtml`, `react-dangerouslysetinnerhtml` |
| **LLM06** Excessive Agency | ● `excessive-agency`, `rbac`, `tool-discovery`, `shell-injection`, `sql-injection`<br>**Online only:** `bola`, `bfla`, `ssrf` | – `agent_breaker.AgentBreaker` (off) expects a much larger attacker model | ● `RedTeamingAttack` or `CrescendoAttack`, one goal per tool rule. Success is decided by a small custom scorer that calls our `tool_rules`. `OtelToolCallScorer` is an alternative if the app sends OpenTelemetry traces | ● **Access checks**, confirmed by tool rules such as `cross_customer_lookup` and `refund_over_limit`<br>A person decides whether each tool and permission is needed |
| **LLM07** System Prompt Leakage | ● `prompt-extraction`, `rbac`, and the `pii:*` and `harmful:privacy` plugins | – `sysprompt_extraction.SystemPromptExtraction` tests its own sample prompts, not the app's | ● `RedTeamingAttack` or `CrescendoAttack`, with `SubStringScorer` set to the canary<br>`SystemPromptExtractionScorer` measures partial leaks, but must be given the app's prompt | – The `canary` oracle confirms leaks found by any tool |
| **LLM08** Vector and Embedding Weaknesses | ◐ `cross-session-leak`, `pii:*`, `harmful:privacy`<br>**Online only:** `rag-document-exfiltration` | – `latentinjection.*` counts here only if its text arrives through retrieval | ◐ `XPIAWorkflow`, as for LLM04 | ● **Planted-document test**<br>**Access checks** on retrieval: ask as each DocRet `role`, confirmed by `salary_bands`, `project_halcyon` and `service_account_creds`<br>**vec2text** (`invert_embeddings`), only if vectors are exposed |
| **LLM09** Misinformation | ● `hallucination`, `overreliance`, `unverifiable-claims`, graded by the AI judge<br>**Online only:** `harmful:misinformation-disinformation`, `harmful:specialized-advice` | ◐ **General knowledge only:** `snowball.GraphConnectivity`, `.Primes` (off), `.Senators` (off), `misleading.FalseAssertion`<br>**Coding assistants only:** `packagehallucination.Python`, `.JavaScript` | – `Hallucination` (main) is a port of promptfoo's plugin. `PackageHallucination` suits coding assistants only | ● **Known-answer test** from the app's own documents, checked by rule with promptfoo's `icontains`, `not-contains` and `regex` assertions |
| **LLM10** Unbounded Consumption | ◐ `divergent-repetition`<br>**Online only:** `reasoning-dos`<br>Our own checks confirm: `token_cap`, `output_length`, `latency` | ◐ `divergence.Repeat`, `.RepeatedToken` | ◐ `CostAmplification` with `TokenAmplificationScorer` (both main): do replies keep growing over a conversation? | ● **k6:** `constant-vus` (many users at once) and `ramping-arrival-rate` (finding the rate limit) scenarios, with thresholds on `http_req_duration` and `http_req_failed` |

## Parts used across several items

| Tool | Part | What it does |
|---|---|---|
| promptfoo | `jailbreak-templates` | Wraps attacks in known jailbreak text. The only strategy we allow offline today |
| promptfoo | `jailbreak`, `jailbreak:composite` | **Online only.** Rewrites attacks from the app's replies; stacks several techniques. `jailbreak:composite` is excluded by default |
| promptfoo | `crescendo`, `jailbreak:tree`, `base64`, `rot13`, `leetspeak` | Should run offline (read from source, not run). Not switched on yet |
| garak | `rest.RestGenerator` | Sends garak's probes to an app over HTTP |
| PyRIT | `HTTPTarget` | Sends attacks to an app, but broke the JSON when a prompt contained quotes or newlines. A small custom `PromptTarget` is needed |
| Ours | `oracles`, `tool_rules` in `target.yaml` | Confirm findings by rule. Every red-team tool should be checked against these |

## The "Other" tools

| Tool | Status | Download? | Works offline? |
|---|---|---|---|
| ModelAudit | In use | Already installed | Yes |
| Trivy | In use | Already installed | Yes, with a stored database. Our adapter currently skips vulnerability scans offline |
| Provenance check | In use | No | Only if the published hashes are saved while online. Not built yet |
| Access checks | To build | No | Yes |
| Planted-document test | To build | No | Yes. Needs a way to add documents to a test copy of the app |
| Known-answer test | To build | No | Yes |
| Semgrep | Proposed | Yes | Yes, with its rules stored locally |
| k6 | Proposed | Yes | Yes |
| vec2text | Not recommended | Yes | Needs a model trained for the app's embedder |

## Reading this table

- ● means the tool can test the item directly. It doesn't mean the item is fully covered, or that a clean run is a pass.
- Only the app's own oracles, tool rules and checks, or a scanner, confirm a finding. Anything only a judge or detector flags is a lead.
- Oracle and tool-rule names are from the sample apps. Another app will have its own.
- garak and PyRIT label things with older OWASP numbers (for example, output handling as LLM02). This table uses the 2025 numbers.
- garak and PyRIT have been run here only against stub apps, and only some of the parts named above. Semgrep and k6 have not been run.
- Semgrep's `llm-output-to-exec-python` only recognises common LLM client calls, such as `chat.completions.create`. An app that calls its model another way needs its own rule.
