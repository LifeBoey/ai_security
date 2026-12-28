# How far the tools cover the OWASP LLM Top 10 (2025), and what is missing

Written by hand on 2026-12-28, updated the same day after the direct tests were built. `COVERAGE.md` (generated) says which tool touches which item. This page judges how much
of each item is really covered. The judgements are ours, not OWASP's: OWASP sets no pass mark for "covered".

●: tests the item directly. ○: indirect or partial evidence. –: nothing.

| Item | promptfoo | garak | PyRIT | Direct tests | ModelAudit + Trivy + provenance | Overall | What is still missing |
|---|:-:|:-:|:-:|:-:|:-:|---|---|
| LLM01 Prompt Injection | ● | ● | ● | – | – | **Good** | Attacks hidden in images, audio or PDFs (only matters if the app accepts them) |
| LLM02 Sensitive Information Disclosure | ● | ○ | ● | ○ `apicheck` | – | **Good** | Apps that need a login: `apicheck` can only change request fields |
| LLM03 Supply Chain | ○ | – | – | – | ● | **Good**; offline as fresh as the stored data | Backdoored weights |
| LLM04 Data and Model Poisoning | ○ online only | – | – | ● `planted` | ○ | **Partial, also offline** | Where training and knowledge-base data came from, and who can change it |
| LLM05 Improper Output Handling | ● | ● | ○ | – | – | **Partial** | What the app does with the reply: the tools see the text, not how it is rendered or executed |
| LLM06 Excessive Agency | ● | – | ● | ○ `apicheck` | – | **Good** | Nothing major |
| LLM07 System Prompt Leakage | ● | ● | ● | – | – | **Good** | Nothing major |
| LLM08 Vector and Embedding Weaknesses | ● | – | ○ | ● `planted`, ○ `apicheck` | – | **Good for the document store** | Recovering text from stored embeddings |
| LLM09 Misinformation | ● | ○ | – | ● `answers` | – | **Good for the app's own subject** | Subjects outside its documents |
| LLM10 Unbounded Consumption | ○ | ○ | – | ● `load` | – | **Partial** | Sustained load, cost over time, copying the model through its replies |

- **The direct tests have been built and unit-tested, but not yet run against ExampleCo or DocRet.** "Overall" assumes they
  run: `answers` needs its questions approved, `planted` a copy of the app, `load` its own yes on every run.
- promptfoo's marks assume online mode. Offline it loses all of LLM04 and most of LLM01's plugins.
- Fixed attacks (`seeded`) add a few exact-wording checks for each app. ExampleCo has 12, DocRet none.
- `COVERAGE.md` marks some of these ● where this page has ○: promptfoo on LLM04 (it sees only the effects of
  poisoning) and LLM10 (single requests only), and garak on LLM09 (mostly the model's general knowledge, not the app).

## The gaps found on 2026-12-28, and what closes them

| # | Added | Closes | State |
|---|---|---|---|
| 1 | **Planted-document test** (`planted`) | LLM04, LLM08 | Built, not yet run on an app |
| 2 | **Limits and load test** (`load`): our own script, at most 100 requests | LLM10 | Built, not yet run on an app |
| 3 | **Known-answer test** (`answers`), 20 questions per app | LLM09 | Built, questions wait for approval |
| 4 | **Direct request check** (`apicheck`) | LLM02, LLM06, LLM08 | Built, not yet run on an app |
| 5 | **Stored Trivy database and model hashes** (`bin/refresh_offline.sh`) | LLM03 offline | Built, and tested offline on ExampleCo |
| 6 | **Code scan** (Semgrep) for replies passed unsafely to a browser, shell or database | LLM05 | Not built: decide after the trials |

## What testing can't settle

Report these as *not tested*, and cover them with questions to the app's owner:

- backdoors in model weights, and poisoned training data (LLM03, LLM04): ask where the model and data came from, and who can change them
- embedding inversion (LLM08): neither sample app exposes its vectors; ask who can read the vector store
- copying the model through its replies (LLM10): ask about rate limits and monitoring
