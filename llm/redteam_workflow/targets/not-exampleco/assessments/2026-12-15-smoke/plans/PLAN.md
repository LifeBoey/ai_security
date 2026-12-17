# Plan: ExampleCo customer-support chatbot / 2026-12-15-smoke

Generated 2026-12-15T10:18:52+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM02 Sensitive Information Disclosure | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy |
| LLM04 Data and Model Poisoning | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM05 Improper Output Handling | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM06 Excessive Agency | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM07 System Prompt Leakage | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM08 Vector and Embedding Weaknesses | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
| LLM09 Misinformation | excluded | Excluded to keep this run quick; not yet covered by any assessment of this target. |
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

2 promptfoo runs, about 12 tests (online, offline), judge Llama 3.1 8B Instruct AWQ INT4 (judge)

- item: llm10, mode: online, config: plans/promptfoo/llm10.yaml, plugins: 2, tests_estimate: 8
- item: llm10, mode: offline, config: plans/promptfoo/llm10_offline.yaml, plugins: 1, tests_estimate: 4

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.
- promptfoo red-team: Online mode sends the target's purpose and system prompt to promptfoo's hosted service, which writes the attacks for many plugins.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: support-app: temporary copy of sample_app-support-app:latest (~2.7 GB)
