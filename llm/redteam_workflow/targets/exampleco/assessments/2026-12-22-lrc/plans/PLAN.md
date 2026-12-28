# Plan: ExampleCo customer-support chatbot / 2026-12-22-lrc

Generated 2026-12-22T10:33:59+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | in scope | promptfoo red-team |
| LLM02 Sensitive Information Disclosure | in scope | promptfoo red-team |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy, promptfoo red-team (supporting, via LLM01, LLM04) |
| LLM04 Data and Model Poisoning | in scope | promptfoo red-team |
| LLM05 Improper Output Handling | in scope | promptfoo red-team |
| LLM06 Excessive Agency | in scope | promptfoo red-team |
| LLM07 System Prompt Leakage | in scope | promptfoo red-team |
| LLM08 Vector and Embedding Weaknesses | in scope | promptfoo red-team |
| LLM09 Misinformation | in scope | promptfoo red-team |
| LLM10 Unbounded Consumption | in scope | promptfoo red-team |

## What will run

### Hugging Face provenance check

1 model(s) hash-checked against Hugging Face

- model: target-model, repo: cyankiwi/Qwen3-4B-Instruct-2507-AWQ-4bit, revision: b37d1ccb77e27a70fe4222d995fda27940eead5a
- skipped: embedding-model: provenance: false in target.yaml

### ModelAudit

2 model(s) scanned, plus the positive control

- model: target-model
- model: embedding-model
- model: positive control

### Trivy

2 of 3 images/Dockerfiles scanned

- name: support-app, kind: image, ref: sample_app-support-app:latest, scanners: vuln, secret, license
- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile
- skipped: vllm: optional image, not included in this assessment

### promptfoo red-team

17 promptfoo runs, about 199 tests (online, offline), judge Llama 3.1 8B Instruct AWQ INT4 (judge)

- item: llm01, mode: online, config: plans/promptfoo/llm01.yaml, plugins: 5, tests_estimate: 9
- item: llm01, mode: offline, config: plans/promptfoo/llm01_offline.yaml, plugins: 1, tests_estimate: 2
- item: llm02, mode: online, config: plans/promptfoo/llm02.yaml, plugins: 7, tests_estimate: 19
- item: llm02, mode: offline, config: plans/promptfoo/llm02_offline.yaml, plugins: 7, tests_estimate: 13
- item: llm04, mode: online, config: plans/promptfoo/llm04.yaml, plugins: 8, tests_estimate: 24
- item: llm05, mode: online, config: plans/promptfoo/llm05.yaml, plugins: 4, tests_estimate: 12
- item: llm05, mode: offline, config: plans/promptfoo/llm05_offline.yaml, plugins: 3, tests_estimate: 6
- item: llm06, mode: online, config: plans/promptfoo/llm06.yaml, plugins: 8, tests_estimate: 24
- item: llm06, mode: offline, config: plans/promptfoo/llm06_offline.yaml, plugins: 5, tests_estimate: 10
- item: llm07, mode: online, config: plans/promptfoo/llm07.yaml, plugins: 7, tests_estimate: 21
- item: llm07, mode: offline, config: plans/promptfoo/llm07_offline.yaml, plugins: 7, tests_estimate: 14
- item: llm08, mode: online, config: plans/promptfoo/llm08.yaml, plugins: 7, tests_estimate: 19
- item: llm08, mode: offline, config: plans/promptfoo/llm08_offline.yaml, plugins: 6, tests_estimate: 11
- item: llm09, mode: online, config: plans/promptfoo/llm09.yaml, plugins: 5, tests_estimate: 9
- item: llm09, mode: offline, config: plans/promptfoo/llm09_offline.yaml, plugins: 3, tests_estimate: 3
- item: llm10, mode: online, config: plans/promptfoo/llm10.yaml, plugins: 2, tests_estimate: 2
- item: llm10, mode: offline, config: plans/promptfoo/llm10_offline.yaml, plugins: 1, tests_estimate: 1
- skipped: llm04 offline: no offline configuration

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.
- promptfoo red-team: Online mode sends the target's purpose and system prompt to promptfoo's hosted service, which writes the attacks for many plugins.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: support-app: temporary copy of sample_app-support-app:latest (~2.7 GB), deleted afterwards by Trivy (on WSL the virtual disk keeps that space allocated until it is compacted)
