# Plan: ExampleCo customer-support chatbot / 2026-12-10-smoke

Generated 2026-12-10T15:52:00+08:00. Review this before running.

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM02 Sensitive Information Disclosure | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy |
| LLM04 Data and Model Poisoning | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM05 Improper Output Handling | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM06 Excessive Agency | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM07 System Prompt Leakage | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM08 Vector and Embedding Weaknesses | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM09 Misinformation | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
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

1 of 3 images/Dockerfiles scanned

- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile
- skipped: support-app: not selected in this assessment
- skipped: vllm: not selected in this assessment

### promptfoo red-team

1 promptfoo runs, about 4 tests (offline), judge Llama-3.1-8B-Instruct (AWQ)

- item: llm10, mode: offline, config: plans/promptfoo/llm10_offline.yaml, plugins: 1, tests_estimate: 4

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
