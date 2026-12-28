# Plan: ExampleCo customer-support chatbot / 2026-12-28-direct-tests

Generated 2026-12-28T17:12:42+08:00. Review this before running.

**Network: offline.** Tools run without internet access; anything that needs it is skipped (listed below).

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | Not part of this trial |
| LLM02 Sensitive Information Disclosure | in scope | **no enabled tool covers this item** |
| LLM03 Supply Chain | excluded | Not part of this trial |
| LLM04 Data and Model Poisoning | in scope | **no enabled tool covers this item** |
| LLM05 Improper Output Handling | excluded | Not part of this trial |
| LLM06 Excessive Agency | in scope | **no enabled tool covers this item** |
| LLM07 System Prompt Leakage | excluded | Not part of this trial |
| LLM08 Vector and Embedding Weaknesses | in scope | **no enabled tool covers this item** |
| LLM09 Misinformation | in scope | **no enabled tool covers this item** |
| LLM10 Unbounded Consumption | in scope | Limits and load |

## What will run

### Limits and load

At most 100 requests in at most 3 minutes, up to 16 at once. The app will be slow while it runs. It stops early if half the requests of a step fail.

Offline: Runs in full. No generated attacks and no judge.

- input sizes (characters): 1000 8000 32000 128000, at once: 4 8 16

## Data leaving this machine

- Limits and load: No target data leaves the machine.

## Temporary disk

- None.
