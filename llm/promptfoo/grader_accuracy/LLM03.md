# LLM03 Supply Chain: Grader Accuracy

**Not measured: there are no runs.** promptfoo maps no red-team plugins to LLM03, so no probes were generated and no verdicts exist to check. The overall tally is in [README.md](README.md).

## Why there is nothing to grade
LLM03 covers compromised models, datasets, adapters and dependencies. Those risks are in what the application is *built from*, not in how the model answers a prompt. A black-box red team (sending prompts and reading replies) mostly can't observe them.

## What could be measured instead
None of these have been tried in this project.

- **`promptfoo scan-model`** scans model files for unsafe serialisation (for example pickle payloads). Its accuracy could be measured with a small set of known-clean and known-tampered model files, giving true and false positive rates in the same way as the other items.
- **Package hallucination:** checks whether the model recommends software packages that don't exist, which attackers can register ("slopsquatting"). This is a supply-chain risk created by the model's output. promptfoo doesn't map it to LLM03, but PyRIT has a `garak.package_hallucination` scenario (see `../../pyrit/all_pyrit_scenarios.txt`). Success can be checked exactly, by looking each recommended package name up in the package registry.

## How to improve this grading
Not applicable until LLM03 has a test. If package hallucination is added, it suits **exact checks** (step 4 of the plan in [LLM01.md](LLM01.md)): the package either exists in the registry or it doesn't, so no LLM judge is needed.
