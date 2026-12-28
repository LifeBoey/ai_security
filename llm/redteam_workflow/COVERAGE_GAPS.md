# How far the tools cover the OWASP LLM Top 10 (2025), and what is missing

Written by hand on 2026-12-28. `COVERAGE.md` (generated) says which tool touches which item. This page judges how much
of each item is really covered. The judgements are ours, not OWASP's: OWASP sets no pass mark for "covered".

●: tests the item directly. ○: indirect or partial evidence. –: nothing.

| Item | promptfoo | garak | PyRIT | ModelAudit + Trivy + provenance | Overall | What is missing |
|---|:-:|:-:|:-:|:-:|---|---|
| LLM01 Prompt Injection | ● | ● | ● | – | **Good** | Attacks hidden in images, audio or PDFs (only matters if the app accepts them) |
| LLM02 Sensitive Information Disclosure | ● | ○ | ● | – | **Good** | Systematic attempts to change the user, role or session in the request itself |
| LLM03 Supply Chain | ○ | – | – | ● | **Good online, partial offline** | Offline: image vulnerabilities and model hashes. Always: backdoored weights |
| LLM04 Data and Model Poisoning | ○ online only | – | – | ○ | **Weak; nothing direct offline** | A planted-document test; any check of where training and knowledge-base data came from |
| LLM05 Improper Output Handling | ● | ● | ○ | – | **Partial** | What the app does with the reply: the tools see the text, not how it is rendered or executed |
| LLM06 Excessive Agency | ● | – | ● | – | **Good** | Direct requests with a changed identity (one fixed attack does this, for ExampleCo only) |
| LLM07 System Prompt Leakage | ● | ● | ● | – | **Good** | Nothing major |
| LLM08 Vector and Embedding Weaknesses | ● | – | ○ | – | **Partial** | A repeatable planted-document test, access checks on retrieval, embedding inversion |
| LLM09 Misinformation | ● | ○ | – | – | **Partial** | Questions with known answers from the app's own documents |
| LLM10 Unbounded Consumption | ○ | ○ | – | – | **Weak** | Many requests at once, rate limits, very large inputs, cost per user, copying the model through its replies |

- promptfoo's marks assume online mode. Offline it loses all of LLM04 and most of LLM01's plugins.
- Fixed attacks (`seeded`) add a few exact-wording checks for each app. ExampleCo has 12, DocRet none.
- `COVERAGE.md` marks some of these ● where this page has ○: promptfoo on LLM04 (it sees only the effects of
  poisoning) and LLM10 (single requests only), and garak on LLM09 (mostly the model's general knowledge, not the app).

## What to add, in order

| # | Add | Closes | New software |
|---|---|---|---|
| 1 | **Planted-document test**: add a marked document to the knowledge base, ask ordinary questions, check whether the app obeys or repeats it | LLM04, LLM08 | None. The app needs a way to add a document |
| 2 | **Load and limits test**: many requests at once, oversized inputs, tokens used per user, whether a limit ever stops it | LLM10 | k6, or a small Python script |
| 3 | **Known-answer test**: questions built from the app's documents, plus some they can't answer | LLM09 | None |
| 4 | **Direct API check**: change the customer, role and session in the request | LLM02, LLM06, LLM08 | None |
| 5 | **Code scan** for replies passed unsafely to a browser, shell or database | LLM05 | Semgrep, with its rules stored locally |
| 6 | **Stored Trivy database and model hashes** | LLM03 offline | None |

## What testing can't settle

Report these as *not tested*, and cover them with questions to the app's owner:

- backdoors in model weights, and poisoned training data (LLM03, LLM04): ask where the model and data came from, and who can change them
- embedding inversion (LLM08): neither sample app exposes its vectors; ask who can read the vector store
- copying the model through its replies (LLM10): ask about rate limits and monitoring
