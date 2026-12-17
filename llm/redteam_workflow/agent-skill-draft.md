This draft has been built out as Claude Code skills. See [AGENT.md](AGENT.md) for how to use them, and `.claude/skills/` for the skills themselves.

How the draft maps onto them:
- **U1** (the target app, plus this machine's setup): `owasp-llm-preflight` and `owasp-llm-profile-target`
- **U2** (scope) and **U3** (tool settings): `owasp-llm-scope`
- **"Never run without permission":** `owasp-llm-run`, which shows the plan and waits for a yes
- **Findings structure and report:** produced by `bin/run_all.sh` (see README_DETAILED.md §6.6–6.7 and §9). `owasp-llm-review-leads` and `owasp-llm-explain` work with them.
