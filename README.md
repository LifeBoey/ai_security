# ai_security

Security checks for AI systems.

| Folder | What it is |
|---|---|
| [`llm`](llm/README.md) | **Start here for the LLM agent:** what it is, and which documents to read |
| [`llm/redteam_workflow`](llm/redteam_workflow/README.md) | Checks an LLM app against the OWASP Top 10 for LLM Applications (2025) and writes a report |
| [`llm/lrc`](llm/lrc/README.md) | A risk assessment of an LLM app that uses those results |
| [`llm/ROADMAP.md`](llm/ROADMAP.md) | What is left to do on the LLM side, in order |
| [`llm/promptfoo`](llm/promptfoo/README.md) | Earlier promptfoo trials, and the sample apps |
| [`agentic`](agentic) | Trials for agentic systems |
| [`cv_asr`](cv_asr) | OWASP Machine Learning Top 10 trials with the ART library |

**What the OWASP LLM checks allow you to say:** an app *was checked against all ten items*, with the caveats in
[COVERAGE_CLAIM.md](llm/redteam_workflow/COVERAGE_CLAIM.md). Never that it passed, or is compliant, certified or secure.
