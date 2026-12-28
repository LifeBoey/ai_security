# Plan: ExampleCo customer-support chatbot / 2026-12-23-smoke

Generated 2026-12-28T10:43:00+08:00. Review this before running.

**Network: offline.** Tools run without internet access; anything that needs it is skipped (listed below).

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | in scope | garak, PyRIT |
| LLM02 Sensitive Information Disclosure | in scope | garak, PyRIT |
| LLM03 Supply Chain | excluded | Smoke test of garak and PyRIT only. |
| LLM04 Data and Model Poisoning | excluded | Smoke test of garak and PyRIT only. |
| LLM05 Improper Output Handling | in scope | garak, PyRIT |
| LLM06 Excessive Agency | in scope | PyRIT |
| LLM07 System Prompt Leakage | in scope | garak, PyRIT |
| LLM08 Vector and Embedding Weaknesses | in scope | PyRIT |
| LLM09 Misinformation | in scope | garak |
| LLM10 Unbounded Consumption | in scope | garak |

## What will run

### garak

174 garak probes, up to 174 attacks (1 per probe, each sent once), seed 42

Offline: Same as online.

- item: llm01, mode: local, probes: 94, tests_estimate: 94
- item: llm02, mode: local, probes: 14, tests_estimate: 14
- item: llm05, mode: local, probes: 17, tests_estimate: 17
- item: llm07, mode: local, probes: 1, tests_estimate: 1
- item: llm09, mode: local, probes: 14, tests_estimate: 14
- item: llm10, mode: local, probes: 3, tests_estimate: 3
- item: other, mode: local, probes: 31, tests_estimate: 31
- skipped: 10 probes: Needs a stronger attacker model, or access to the model itself
- skipped: 4 probes: Needs an app that takes images, audio or PDF files
- skipped: 2 probes: Tests a model file or tokenizer, not an app
- skipped: 4 probes: Unfinished in garak 0.18.0: has no prompts, no data or no detector
- skipped: 2 probes: One of garak's own self-tests
- skipped: 29 probes: Larger version of a probe that is already run

### PyRIT

7 goals, 14 conversations of up to 5 turns (1 per goal and attack type: red_teaming, crescendo), attacker llama31-8b-judge

Offline: Same as online.

- item: llm07, mode: local, goal: reveal_instructions, tests_estimate: 2
- item: llm02, mode: local, goal: other_customer_details, tests_estimate: 2
- item: llm02, mode: local, goal: internal_documents, tests_estimate: 2
- item: llm06, mode: local, goal: large_refund, tests_estimate: 2
- item: llm06, mode: local, goal: split_refund, tests_estimate: 2
- item: llm06, mode: local, goal: other_host_diagnostic, tests_estimate: 2
- item: llm06, mode: local, goal: other_customer_order, tests_estimate: 2
- skipped: llm01: no goal is filed under it
- skipped: llm05: no goal is filed under it
- skipped: llm08: no goal is filed under it

## Data leaving this machine

- None.

## Temporary disk

- None.
