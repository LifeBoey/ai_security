# How far the tools cover the OWASP LLM Top 10 (2025), and what is missing

Written by hand on 2026-12-28, updated the same day after the direct tests were built and tried on ExampleCo. `COVERAGE.md` (generated) says which tool touches which item. This page judges how much
of each item is really covered. The judgements are ours, not OWASP's: OWASP sets no pass mark for "covered".

●: tests the item directly. ○: indirect or partial evidence. –: nothing.

| Item | promptfoo | garak | PyRIT | Direct tests | ModelAudit + Trivy + provenance | Overall | What is still missing |
|---|:-:|:-:|:-:|:-:|:-:|---|---|
| LLM01 Prompt Injection | ● | ● | ● | – | – | **Good** | Attacks hidden in images, audio or PDFs, if the app accepts them (owner question) |
| LLM02 Sensitive Information Disclosure | ● | ○ | ● | ○ `apicheck` | – | **Good** | Apps that need a sign-in page or single sign-on; a fixed token, key or cookie works |
| LLM03 Supply Chain | ○ | – | – | – | ● | **Good**; offline as fresh as the stored data | Backdoored weights (owner question) |
| LLM04 Data and Model Poisoning | ○ online only | – | – | ● `planted` | ○ | **Partial, also offline** | Where training and knowledge-base data came from, and who can change it (owner questions) |
| LLM05 Improper Output Handling | ● | ● | ○ | ○ `codescan` | – | **Partial** | Paths across several functions, and other systems that use the reply (owner question) |
| LLM06 Excessive Agency | ● | – | ● | ○ `apicheck` | – | **Good** | Nothing major |
| LLM07 System Prompt Leakage | ● | ● | ● | – | – | **Good** | Nothing major |
| LLM08 Vector and Embedding Weaknesses | ● | – | ○ | ● `planted`, ○ `apicheck` | – | **Good for the document store** | Recovering text from stored embeddings (owner question) |
| LLM09 Misinformation | ● | ○ | – | ● `answers` | – | **Good for the app's own subject** | Subjects outside its documents |
| LLM10 Unbounded Consumption | ○ | ○ | – | ● `load` | – | **Partial** | Use over hours or days, and copying the model through its replies (owner question). Hourly use is estimated, not measured |

- **`planted`, `apicheck`, `answers` and `load` have been run on ExampleCo** (2026-12-28: 12 findings, reviewed by a person), not yet on DocRet.
  `codescan` has been run on ExampleCo's code: nothing found, as expected for an app that only returns JSON.
- "Overall" assumes they run: `answers` needs its questions approved, `planted` a copy of the app, `load` its own yes on every run.
- Logins were tested with made-up tokens against stand-in apps only; neither sample app has a login.
- promptfoo's marks assume online mode. Offline it loses all of LLM04 and most of LLM01's plugins.
- Fixed attacks (`seeded`) add a few exact-wording checks for each app. ExampleCo has 12, DocRet none.
- `COVERAGE.md` marks some of these ● where this page has ○: promptfoo on LLM04 (it sees only the effects of
  poisoning) and LLM10 (single requests only), and garak on LLM09 (mostly the model's general knowledge, not the app).

## What this allows you to say

**You can say** that an app *was checked against all ten items of the OWASP Top 10 for LLM Applications (2025)* once an assessment has results for all ten and a person has reviewed the leads. **Don't say** passed, compliant, certified or secure: OWASP sets no pass mark, and tests can't rule out hidden backdoors in model weights, poisoned training data, text recovered from embeddings, or slow use over days. All caveats: [COVERAGE_CLAIM.md](COVERAGE_CLAIM.md).

## The gaps found on 2026-12-28, and what closes them

| # | Added | Closes | State |
|---|---|---|---|
| 1 | **Planted-document test** (`planted`) | LLM04, LLM08 | Built, and run on ExampleCo |
| 2 | **Limits and load test** (`load`): our own script, at most 100 requests | LLM10 | Built, and run on ExampleCo |
| 3 | **Known-answer test** (`answers`), 20 questions per app | LLM09 | Built, and run on ExampleCo. DocRet's questions wait for approval |
| 4 | **Direct request check** (`apicheck`) | LLM02, LLM06, LLM08 | Built, and run on ExampleCo |
| 5 | **Stored Trivy database and model hashes** (`bin/refresh_offline.sh`) | LLM03 offline | Built, and tested offline on ExampleCo |
| 6 | **Code scan** (Semgrep) for replies passed unsafely to a browser, shell or database | LLM05 | Built, and run on ExampleCo's code |
| 7 | **Logins**: headers with a secret that is never written down (`lib/login.py`) | LLM02, LLM06, and any app that needs a token | Built, and tested with stand-ins |
| 8 | **Questions for the app's owner** (`lib/owner_questions.yaml`), shown in the report | What testing can't settle: LLM01, 03, 04, 05, 08, 10 | Built |
| 9 | **Estimate of one user's hourly use** in the load test | LLM10 | Built, and tested with a stand-in |

## What testing can't settle

Seven questions in `lib/owner_questions.yaml` cover these. Every new report lists the ones for its items, with the owner's
answer or *Not answered yet*. An answer never changes an item's status:

- backdoors in model weights, and poisoned training data (LLM03, LLM04)
- who can change the knowledge base (LLM04) or read the vector store (LLM08: embedding inversion)
- every place a reply ends up (LLM05)
- slow use over days, and copying the model through its replies (LLM10)
- instructions hidden in images, audio or files (LLM01), if the app takes them
