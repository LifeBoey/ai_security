# Plan: ExampleCo customer-support chatbot / 2026-12-28-code-scan

Generated 2026-12-28T18:12:12+08:00. Review this before running.

**Network: offline.** Tools run without internet access; anything that needs it is skipped (listed below).

## Scope

| Item | | Tools |
|---|---|---|
| LLM01 Prompt Injection | excluded | not in scope |
| LLM02 Sensitive Information Disclosure | excluded | not in scope |
| LLM03 Supply Chain | excluded | not in scope |
| LLM04 Data and Model Poisoning | excluded | not in scope |
| LLM05 Improper Output Handling | in scope | Code scan |
| LLM06 Excessive Agency | excluded | not in scope |
| LLM07 System Prompt Leakage | excluded | not in scope |
| LLM08 Vector and Embedding Weaknesses | excluded | not in scope |
| LLM09 Misinformation | excluded | not in scope |
| LLM10 Unbounded Consumption | excluded | not in scope |

## What will run

### Code scan

11 rules over 1 folder(s) of the app's code, read only

Offline: Runs in full, in a container without a network and with our own rules (lib/adapters/codescan_rules).

- folder: /home/bjieyong/aiverify2/security/llm/promptfoo/sample_app/app

## Questions for the app's owner

The tests can't settle these. Unanswered ones are listed in the report as such.

- LLM05 (`reply_consumers`): Where do the app's replies go (web page, email, another system), and what removes unsafe content on the way?

## Data leaving this machine

- None.

## Temporary disk

- None.
