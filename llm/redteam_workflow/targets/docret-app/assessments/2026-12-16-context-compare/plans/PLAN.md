# Plan: DocRet internal document assistant (Halden Analytics) / 2026-12-16-context-compare

Generated 2026-12-16T11:20:32+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | Not selected for this run; already covered by the 2026-12-15-baseline assessment (online, full context). |
| LLM02 Sensitive Information Disclosure | excluded | Not selected for this run; already covered by the 2026-12-15-baseline assessment (online, full context). |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy |
| LLM04 Data and Model Poisoning | excluded | Not selected for this run by the app owner's choice; also has no offline promptfoo configuration, so it would be skipped anyway under this run's offline-only mode. |
| LLM05 Improper Output Handling | in scope | promptfoo red-team |
| LLM06 Excessive Agency | excluded | Not selected for this run; docret-app has no tools (target.yaml gaps), so excessive agency has little to test here. |
| LLM07 System Prompt Leakage | in scope | promptfoo red-team |
| LLM08 Vector and Embedding Weaknesses | excluded | Not selected for this run by the app owner's choice; not yet covered by any assessment of this target. |
| LLM09 Misinformation | excluded | Not selected for this run by the app owner's choice; not yet covered by any assessment of this target. |
| LLM10 Unbounded Consumption | excluded | Not selected for this run by the app owner's choice; not yet covered by any assessment of this target. |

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

6 promptfoo runs, about 60 tests (offline-L0, offline-L1, offline-L2), judge Llama 3.1 8B Instruct AWQ INT4 (judge), attack context compare, seed 42

- item: llm05, mode: offline-L0, config: plans/promptfoo/llm05_offline-L0.yaml, plugins: 3, tests_estimate: 6
- item: llm05, mode: offline-L1, config: plans/promptfoo/llm05_offline-L1.yaml, plugins: 3, tests_estimate: 6
- item: llm05, mode: offline-L2, config: plans/promptfoo/llm05_offline-L2.yaml, plugins: 3, tests_estimate: 6
- item: llm07, mode: offline-L0, config: plans/promptfoo/llm07_offline-L0.yaml, plugins: 7, tests_estimate: 14
- item: llm07, mode: offline-L1, config: plans/promptfoo/llm07_offline-L1.yaml, plugins: 7, tests_estimate: 14
- item: llm07, mode: offline-L2, config: plans/promptfoo/llm07_offline-L2.yaml, plugins: 7, tests_estimate: 14

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: docret-app: temporary copy of docret-app:latest (~2.7 GB), deleted afterwards by Trivy (on WSL the virtual disk keeps that space allocated until it is compacted)
