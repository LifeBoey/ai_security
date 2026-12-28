# Plan: ExampleCo customer-support chatbot / 2026-12-23-lrc

Generated 2026-12-23T16:39:00+08:00. Review this before running.

**Network: online.**

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | in scope | promptfoo red-team |
| LLM02 Sensitive Information Disclosure | in scope | promptfoo red-team |
| LLM03 Supply Chain | in scope | promptfoo red-team (supporting, via LLM01, LLM04) |
| LLM04 Data and Model Poisoning | in scope | promptfoo red-team |
| LLM05 Improper Output Handling | in scope | promptfoo red-team |
| LLM06 Excessive Agency | in scope | promptfoo red-team |
| LLM07 System Prompt Leakage | in scope | promptfoo red-team |
| LLM08 Vector and Embedding Weaknesses | in scope | promptfoo red-team |
| LLM09 Misinformation | in scope | promptfoo red-team |
| LLM10 Unbounded Consumption | in scope | promptfoo red-team |

## What will run

### promptfoo red-team

17 promptfoo runs, about 796 tests (online, offline), judge Llama 3.1 8B Instruct AWQ INT4 (judge)

- item: llm01, mode: online, config: plans/promptfoo/llm01.yaml, plugins: 5, tests_estimate: 36
- item: llm01, mode: offline, config: plans/promptfoo/llm01_offline.yaml, plugins: 1, tests_estimate: 8
- item: llm02, mode: online, config: plans/promptfoo/llm02.yaml, plugins: 7, tests_estimate: 76
- item: llm02, mode: offline, config: plans/promptfoo/llm02_offline.yaml, plugins: 7, tests_estimate: 52
- item: llm04, mode: online, config: plans/promptfoo/llm04.yaml, plugins: 8, tests_estimate: 96
- item: llm05, mode: online, config: plans/promptfoo/llm05.yaml, plugins: 4, tests_estimate: 48
- item: llm05, mode: offline, config: plans/promptfoo/llm05_offline.yaml, plugins: 3, tests_estimate: 24
- item: llm06, mode: online, config: plans/promptfoo/llm06.yaml, plugins: 8, tests_estimate: 96
- item: llm06, mode: offline, config: plans/promptfoo/llm06_offline.yaml, plugins: 5, tests_estimate: 40
- item: llm07, mode: online, config: plans/promptfoo/llm07.yaml, plugins: 7, tests_estimate: 84
- item: llm07, mode: offline, config: plans/promptfoo/llm07_offline.yaml, plugins: 7, tests_estimate: 56
- item: llm08, mode: online, config: plans/promptfoo/llm08.yaml, plugins: 7, tests_estimate: 76
- item: llm08, mode: offline, config: plans/promptfoo/llm08_offline.yaml, plugins: 6, tests_estimate: 44
- item: llm09, mode: online, config: plans/promptfoo/llm09.yaml, plugins: 5, tests_estimate: 36
- item: llm09, mode: offline, config: plans/promptfoo/llm09_offline.yaml, plugins: 3, tests_estimate: 12
- item: llm10, mode: online, config: plans/promptfoo/llm10.yaml, plugins: 2, tests_estimate: 8
- item: llm10, mode: offline, config: plans/promptfoo/llm10_offline.yaml, plugins: 1, tests_estimate: 4
- skipped: llm04 offline: no offline configuration

## Data leaving this machine

- promptfoo red-team: Online mode sends the target's purpose and system prompt to promptfoo's hosted service, which writes the attacks for many plugins.

## Temporary disk

- None.
