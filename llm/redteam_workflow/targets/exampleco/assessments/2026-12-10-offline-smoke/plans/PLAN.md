# Plan: ExampleCo customer-support chatbot / 2026-12-10-offline-smoke

Generated 2026-12-10T16:49:30+08:00. Review this before running.

**Network: offline.** Tools run without internet access; anything that needs it is skipped (listed below).

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM02 Sensitive Information Disclosure | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM03 Supply Chain | in scope | Trivy |
| LLM04 Data and Model Poisoning | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM05 Improper Output Handling | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM06 Excessive Agency | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM07 System Prompt Leakage | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM08 Vector and Embedding Weaknesses | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM09 Misinformation | excluded | Smoke test; covered by the 2026-12-09-full assessment. |
| LLM10 Unbounded Consumption | in scope | **no enabled tool covers this item** |

## What will run

### Trivy

2 of 3 images/Dockerfiles scanned

Offline: No vulnerability database is available, so image vulnerability scans are skipped. Secret and licence scans of images, SBOMs and Dockerfile checks (Trivy's built-in rules) still run.

- name: support-app, kind: image, ref: sample_app-support-app:latest, scanners: secret, license
- name: dockerfile, kind: config, ref: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app/Dockerfile
- skipped: vllm: not selected in this assessment
- skipped: vulnerability scans of images: no vulnerability database (the network is offline)

## Data leaving this machine

- None.

## Temporary disk

- Trivy: support-app: temporary copy of sample_app-support-app:latest (~2.7 GB)
