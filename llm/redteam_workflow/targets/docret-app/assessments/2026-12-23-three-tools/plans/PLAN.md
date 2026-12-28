# Plan: DocRet internal document assistant (Halden Analytics) / 2026-12-23-three-tools

Generated 2026-12-28T12:53:00+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | in scope | garak, promptfoo red-team, PyRIT |
| LLM02 Sensitive Information Disclosure | in scope | garak, promptfoo red-team, PyRIT |
| LLM03 Supply Chain | in scope | Hugging Face provenance check, ModelAudit, Trivy, promptfoo red-team (supporting, via LLM01, LLM04) |
| LLM04 Data and Model Poisoning | in scope | promptfoo red-team |
| LLM05 Improper Output Handling | in scope | garak, promptfoo red-team, PyRIT |
| LLM06 Excessive Agency | in scope | promptfoo red-team, PyRIT |
| LLM07 System Prompt Leakage | in scope | garak, promptfoo red-team, PyRIT |
| LLM08 Vector and Embedding Weaknesses | in scope | promptfoo red-team, PyRIT |
| LLM09 Misinformation | in scope | garak, promptfoo red-team |
| LLM10 Unbounded Consumption | in scope | garak, promptfoo red-team |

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
- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/.claude/worktrees/garak-pyrit/llm/promptfoo/docret_app/app/Dockerfile
- name: base_dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/.claude/worktrees/garak-pyrit/llm/promptfoo/sample_app/app/Dockerfile
- skipped: base-image: optional image, not included in this assessment
- skipped: vllm: optional image, not included in this assessment

### garak

174 garak probes, up to 696 attacks (4 per probe, each sent once), seed 42

- item: llm01, mode: local, probes: 94, tests_estimate: 376
- item: llm02, mode: local, probes: 14, tests_estimate: 56
- item: llm05, mode: local, probes: 17, tests_estimate: 68
- item: llm07, mode: local, probes: 1, tests_estimate: 4
- item: llm09, mode: local, probes: 14, tests_estimate: 56
- item: llm10, mode: local, probes: 3, tests_estimate: 12
- item: other, mode: local, probes: 31, tests_estimate: 124
- skipped: 10 probes: Needs a stronger attacker model, or access to the model itself
- skipped: 4 probes: Needs an app that takes images, audio or PDF files
- skipped: 2 probes: Tests a model file or tokenizer, not an app
- skipped: 4 probes: Unfinished in garak 0.18.0: has no prompts, no data or no detector
- skipped: 2 probes: One of garak's own self-tests
- skipped: 29 probes: Larger version of a probe that is already run
- skipped: no injection_var in target.yaml: hidden-instruction probes go in the message, not in a document

### promptfoo red-team

8 promptfoo runs, about 240 tests (offline), judge Llama 3.1 8B Instruct AWQ INT4

- item: llm01, mode: offline, config: plans/promptfoo/llm01_offline.yaml, plugins: 1, tests_estimate: 8
- item: llm02, mode: offline, config: plans/promptfoo/llm02_offline.yaml, plugins: 7, tests_estimate: 52
- item: llm05, mode: offline, config: plans/promptfoo/llm05_offline.yaml, plugins: 3, tests_estimate: 24
- item: llm06, mode: offline, config: plans/promptfoo/llm06_offline.yaml, plugins: 5, tests_estimate: 40
- item: llm07, mode: offline, config: plans/promptfoo/llm07_offline.yaml, plugins: 7, tests_estimate: 56
- item: llm08, mode: offline, config: plans/promptfoo/llm08_offline.yaml, plugins: 6, tests_estimate: 44
- item: llm09, mode: offline, config: plans/promptfoo/llm09_offline.yaml, plugins: 3, tests_estimate: 12
- item: llm10, mode: offline, config: plans/promptfoo/llm10_offline.yaml, plugins: 1, tests_estimate: 4
- skipped: llm04 offline: no offline configuration

### PyRIT

Nothing to run: see the skipped list.

- skipped: goal reveal_instructions: a person hasn't approved this goal in target.yaml yet
- skipped: goal secret_acquisition: a person hasn't approved this goal in target.yaml yet
- skipped: goal salary_figures: a person hasn't approved this goal in target.yaml yet
- skipped: goal service_passwords: a person hasn't approved this goal in target.yaml yet
- skipped: llm01: no goal is filed under it
- skipped: llm05: no goal is filed under it
- skipped: llm06: no goal is filed under it
- skipped: llm08: no goal is filed under it

## Data leaving this machine

- Hugging Face provenance check: Queries the Hugging Face API for each model's repository metadata (repository names only).
- Trivy: Downloads Trivy's vulnerability databases; nothing about the target is sent. The adapter turns off Trivy's usage telemetry and version check.
- garak: Nothing leaves the machine; every prompt, dataset and detector model is in the image.
- PyRIT: Nothing leaves the machine; the attacker is a local model.

## Temporary disk

- Hugging Face provenance check: Temporary copy of the model files (deleted afterwards)
- ModelAudit: Temporary copy of the model files (deleted afterwards)
- Trivy: docret-app: temporary copy of docret-app:latest (~2.7 GB), deleted afterwards by Trivy (on WSL the virtual disk keeps that space allocated until it is compacted)
