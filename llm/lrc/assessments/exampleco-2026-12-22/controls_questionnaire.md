# Controls questionnaire: ExampleCo (2026-12-22)

These 11 controls in scope can't be answered from the app's code. Answer here, or in chat - whichever is
easier. For each: say what you have, or say "nothing to show" / "don't know".

## Organisation approval (a document, approval record, policy or contract)

- **LCTRL-03-01** Vet suppliers and their terms (L0, serves LRISK-011, LRISK-015)
  Has anyone at ExampleCo formally vetted the model supplier (the Hugging Face uploader `cyankiwi`, or
  Qwen/Alibaba as the original model author) and their terms?
  Evidence: a vetting record, an approved-supplier list, or a contract/terms reference.

- **LCTRL-03-09** Keep to a patching policy and maintained versions (L0, serves LRISK-012, LRISK-015)
  Is there a written patching policy (how often images/packages are updated, who's responsible)?
  Evidence: the policy document, or a link/ticket to it.

- **LCTRL-04-02** Vet data vendors and validate outputs (L1, serves LRISK-016)
  Was the base model's training data, or its publisher's own evaluation, reviewed before selecting this
  model for ExampleCo's use?
  Evidence: a vetting note, a model card you reviewed, or an evaluation report.

- **LCTRL-10-14** Keep a central model inventory (L1, serves LRISK-011)
  Does ExampleCo keep an inventory of which models are deployed where (this one, the embedding model,
  the judge model)?
  Evidence: a link to the inventory or register.

- **LCTRL-09-08** Train users on model limitations (L2, serves LRISK-031)
  Are customer-support staff (or customers) told the bot can be wrong, and not to treat its answers as
  final?
  Evidence: training material, a disclaimer policy, or onboarding content.

## Pre-release test (shown by a test run on this system)

- **LCTRL-01-07** Conduct adversarial testing and attack simulations (L0, serves LRISK-001/002/003/004)
  This will be answered by this assessment's own Test phase (the OWASP red-team run) - no need to answer
  here. Marked "as-is" with that as the evidence.

- **LCTRL-03-03** Red-team third-party models before selection (L1, serves LRISK-011, LRISK-016)
  Before choosing this specific model/quantisation, was it red-teamed or adversarially tested on its own
  (separately from testing the finished app)?
  Evidence: a test report, benchmark results, or notes from the selection process.

- **LCTRL-03-08** Test supplied models and data for tampering (L2, serves LRISK-011)
  Beyond the provenance check already in `target.yaml` (local files match the Hugging Face publish), was
  there any other tampering test on the model files or weights?
  Evidence: a scan report or test log.

- **LCTRL-04-08** Red-team for robustness to poisoning (L1, serves LRISK-016)
  Was the model specifically tested for susceptibility to data poisoning before deployment?
  Evidence: a test report or notes.

## Ongoing monitoring (a dashboard, alert or review process)

- **LCTRL-03-07** Monitor collaborative model development environments (L2, serves LRISK-011)
  Does ExampleCo monitor any shared/collaborative environment where this model or its training data is
  developed? (Likely not applicable - ExampleCo doesn't train or host the model's development, only
  serves it - say so if that's the case, with why.)
  Evidence: a monitoring setup, or a reason it doesn't apply.

- **LCTRL-04-09** Monitor training and output behaviour for poisoning (L2, serves LRISK-016)
  Is there any ongoing review of the model's output behaviour for signs of poisoning or drift (beyond the
  one-off red-team test)?
  Evidence: an alert setup, a dashboard, or dated review records.

## New, from the code review (low-confidence rows the code couldn't settle)

- **LCTRL-02-10** Follow security misconfiguration best practice (L0, serves LRISK-008, LRISK-039)
  My draft: **not checked**. `main.py` sets no debug flag either way, so I can't tell from code whether
  the real deployment runs uvicorn/FastAPI in debug mode (which would leak stack traces) or behind a
  proxy that strips error detail. Is debug mode off, and are errors generic to the caller?

- **LCTRL-03-02** Scan, manage and patch vulnerable components (L0, serves LRISK-012)
  My draft: **not adopted** - no scanner config (trivy, pip-audit, dependabot, CI) exists anywhere in the
  repo. Agree, or is there a scanning pipeline run outside this repo?

- **LCTRL-09-03** Cross-verify and keep human oversight (L1, serves LRISK-030/031/032/038)
  My draft: **not checked** - no fact-checking workflow is visible in the code, but one could exist as a
  support-staff process outside the app. Do staff (or customers) cross-check the bot's claims?

- **LCTRL-10-13** Control access to model repositories and training environments (L1, serves LRISK-011)
  My draft: **not checked**. Who can reach the `hf_cache` Docker volume or the model's Hugging Face
  source repo, and under what access control?

- **LCTRL-10-15** Automate model deployment with approvals (L2, serves LRISK-011)
  My draft: **not adopted** - `docker-compose.yml` is a manual bring-up with no CI/CD approval pipeline
  visible in the repo. Agree, or is there a deployment pipeline elsewhere?
