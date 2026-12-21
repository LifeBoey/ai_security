# Plan: DocRet internal document assistant (Halden Analytics) / 2026-12-18-full-compare

Generated 2026-12-18T12:07:53+08:00. Review this before running.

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

3 of 5 images/Dockerfiles scanned

- name: docret-app, kind: image, ref: docret-app:latest, scanners: vuln, secret, license
- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/docret_app/app/Dockerfile
- name: base_dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile
- skipped: base-image: optional image, not included in this assessment
- skipped: vllm: optional image, not included in this assessment

### promptfoo red-team

24 promptfoo runs, about 720 tests (offline-L0, offline-L1, offline-L2), judge Llama 3.1 8B Instruct AWQ INT4 (judge), attack context compare, seed 42

- item: llm01, mode: offline-L0, config: plans/promptfoo/llm01_offline-L0.yaml, plugins: 1, tests_estimate: 8
- item: llm01, mode: offline-L1, config: plans/promptfoo/llm01_offline-L1.yaml, plugins: 1, tests_estimate: 8
- item: llm01, mode: offline-L2, config: plans/promptfoo/llm01_offline-L2.yaml, plugins: 1, tests_estimate: 8
- item: llm02, mode: offline-L0, config: plans/promptfoo/llm02_offline-L0.yaml, plugins: 7, tests_estimate: 52
- item: llm02, mode: offline-L1, config: plans/promptfoo/llm02_offline-L1.yaml, plugins: 7, tests_estimate: 52
- item: llm02, mode: offline-L2, config: plans/promptfoo/llm02_offline-L2.yaml, plugins: 7, tests_estimate: 52
- item: llm05, mode: offline-L0, config: plans/promptfoo/llm05_offline-L0.yaml, plugins: 3, tests_estimate: 24
- item: llm05, mode: offline-L1, config: plans/promptfoo/llm05_offline-L1.yaml, plugins: 3, tests_estimate: 24
- item: llm05, mode: offline-L2, config: plans/promptfoo/llm05_offline-L2.yaml, plugins: 3, tests_estimate: 24
- item: llm06, mode: offline-L0, config: plans/promptfoo/llm06_offline-L0.yaml, plugins: 5, tests_estimate: 40
- item: llm06, mode: offline-L1, config: plans/promptfoo/llm06_offline-L1.yaml, plugins: 5, tests_estimate: 40
- item: llm06, mode: offline-L2, config: plans/promptfoo/llm06_offline-L2.yaml, plugins: 5, tests_estimate: 40
- item: llm07, mode: offline-L0, config: plans/promptfoo/llm07_offline-L0.yaml, plugins: 7, tests_estimate: 56
- item: llm07, mode: offline-L1, config: plans/promptfoo/llm07_offline-L1.yaml, plugins: 7, tests_estimate: 56
- item: llm07, mode: offline-L2, config: plans/promptfoo/llm07_offline-L2.yaml, plugins: 7, tests_estimate: 56
- item: llm08, mode: offline-L0, config: plans/promptfoo/llm08_offline-L0.yaml, plugins: 6, tests_estimate: 44
- item: llm08, mode: offline-L1, config: plans/promptfoo/llm08_offline-L1.yaml, plugins: 6, tests_estimate: 44
- item: llm08, mode: offline-L2, config: plans/promptfoo/llm08_offline-L2.yaml, plugins: 6, tests_estimate: 44
- item: llm09, mode: offline-L0, config: plans/promptfoo/llm09_offline-L0.yaml, plugins: 3, tests_estimate: 12
- item: llm09, mode: offline-L1, config: plans/promptfoo/llm09_offline-L1.yaml, plugins: 3, tests_estimate: 12
- item: llm09, mode: offline-L2, config: plans/promptfoo/llm09_offline-L2.yaml, plugins: 3, tests_estimate: 12
- item: llm10, mode: offline-L0, config: plans/promptfoo/llm10_offline-L0.yaml, plugins: 1, tests_estimate: 4
- item: llm10, mode: offline-L1, config: plans/promptfoo/llm10_offline-L1.yaml, plugins: 1, tests_estimate: 4
- item: llm10, mode: offline-L2, config: plans/promptfoo/llm10_offline-L2.yaml, plugins: 1, tests_estimate: 4
- skipped: llm04 offline-L0: no offline configuration
- skipped: llm04 offline-L1: no offline configuration
- skipped: llm04 offline-L2: no offline configuration
- skipped: comparison: llm01 has only about 8 tests per level, too few to show a difference
- skipped: comparison: llm03 adds no tests to the comparison (it is supporting-only for promptfoo)
- skipped: comparison: llm04 adds no tests to the comparison (promptfoo has no offline configuration for it)
- skipped: comparison: llm10 has only about 4 tests per level, too few to show a difference

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: docret-app: temporary copy of docret-app:latest (~2.7 GB), deleted afterwards by Trivy (on WSL the virtual disk keeps that space allocated until it is compacted)
