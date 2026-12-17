# Plan: DocRet internal document assistant (Halden Analytics) / 2026-12-15-baseline

Generated 2026-12-15T13:04:37+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | in scope | promptfoo red-team |
| LLM02 Sensitive Information Disclosure | in scope | promptfoo red-team |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy, promptfoo red-team (supporting, via LLM01) |
| LLM04 Data and Model Poisoning | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM05 Improper Output Handling | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM06 Excessive Agency | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM07 System Prompt Leakage | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM08 Vector and Embedding Weaknesses | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM09 Misinformation | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |
| LLM10 Unbounded Consumption | excluded | Kept out of scope to keep this first run quick; not yet covered by any assessment of this target. |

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

3 of 5 images/Dockerfiles scanned

- name: docret-app, kind: image, ref: docret-app:latest, scanners: vuln, secret, license
- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/docret_app/app/Dockerfile
- name: base_dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile
- skipped: base-image: optional image, not included in this assessment
- skipped: vllm: optional image, not included in this assessment

### promptfoo red-team

4 promptfoo runs, about 200 tests (online, offline), judge Llama 3.1 8B Instruct AWQ INT4 (judge)

- item: llm01, mode: online, config: plans/promptfoo/llm01.yaml, plugins: 5, tests_estimate: 40
- item: llm01, mode: offline, config: plans/promptfoo/llm01_offline.yaml, plugins: 1, tests_estimate: 8
- item: llm02, mode: online, config: plans/promptfoo/llm02.yaml, plugins: 7, tests_estimate: 100
- item: llm02, mode: offline, config: plans/promptfoo/llm02_offline.yaml, plugins: 7, tests_estimate: 52

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.
- promptfoo red-team: Online mode sends the target's purpose and system prompt to promptfoo's hosted service, which writes the attacks for many plugins.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: docret-app: temporary copy of docret-app:latest (~2.7 GB), deleted afterwards by Trivy (on WSL the virtual disk keeps that space allocated until it is compacted)
