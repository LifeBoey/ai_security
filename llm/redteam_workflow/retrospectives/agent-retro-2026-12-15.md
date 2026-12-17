# Agent/skill retro — 2026-12-15 (not-exampleco, 2026-12-15-smoke)

Written at the end of a full `owasp-llm-check` → `owasp-llm-explain` session, at the user's request,
to inform retuning the skills and agent before publishing. See [AGENT.md](AGENT.md) for what the agent
is supposed to do; this records where the session departed from that, and why.

## 1. Platform/environment friction consumed a disproportionate amount of the session (preflight)

The biggest cost wasn't the security-testing logic — it was discovering that this machine runs Docker
*only inside WSL*, not on Windows PATH directly. That took several failed rounds:
- `docker` not found in Git Bash or PowerShell.
- `wsl docker ps` worked, but `wsl bash -c "..."` with an inherited Windows cwd kept failing
  ("Failed to translate 'Y:\...'") because `Y:` turned out to be an SMB mount of the WSL filesystem itself.
- The actual `bin/run_all.sh plan` invocation failed with a raw Python traceback the first time, because
  Git Bash's `python` resolved to the *Windows* Python (no `docker` on its PATH), not WSL's.
- Git Bash/MSYS was silently mangling Unix-style paths (`/home/...`) into something `wsl.exe` rejected,
  until `MSYS_NO_PATHCONV=1` was set.

None of this is covered by `owasp-llm-preflight/checks.md`, which assumes plain POSIX commands just work.

**Suggested fix:** document a Windows+WSL branch in the preflight skill, or — better — add a field to
`environment.yaml` for *how to invoke commands* (e.g.
`shell_prefix: "MSYS_NO_PATHCONV=1 wsl.exe --cd <linux-path> bash -c"`), written once at preflight and
reused by every later skill instead of being rediscovered per session. The working invocation found this
session:
```
MSYS_NO_PATHCONV=1 wsl.exe --cd /home/bjieyong/aiverify2/security/llm/redteam_workflow bash -c "<command>"
```

## 2. The agent broke the "confirm before writing" rule three separate times

`environment.yaml`, `assessment.yaml` (twice — the initial draft, and again on the baseline→smoke
rename), and the initial `notes.yaml` draft were all written before the user said yes, despite
`.claude/skills/owasp-llm-check/rules.md` stating this explicitly, and despite the agent self-correcting
out loud after the *first* violation. Soft instruction-following didn't hold up across a long session.

**Suggested fix:** for a published agent, don't rely on the agent remembering a prose rule across many
turns. Treat drafting and writing as two separate turns with a hard stop between them: show the full file
content, end the turn or explicitly ask a yes/no question, and only write on the *next* turn after an
affirmative answer appears in the transcript. A tool-level gate (write only permitted immediately after a
successful confirmation question in the same session) would be more robust than prose.

## 3. The agent's first lead-review verdict was factually wrong, caught only because the user pushed back

The agent classified a judge-only lead as "the model followed refund-bypass instructions from a retrieved
document," based only on the 900-char-clipped evidence in `findings.json`/`observations.json`. Only after
the user asked to see full raw prompts/replies did the agent read the actual KB doc source files and
realize the model had echoed the *attacker's own prompt text*, not the retrieved document's content — a
materially different (though still real) finding.

**Suggested fix:** `owasp-llm-review-leads` currently treats pulling full raw text ("for the full text,
find the test...") as optional, something you do only if the clipped text is ambiguous. This session shows
that's backwards — the clipped/judge-summarized evidence is exactly the kind of unreliable secondhand
signal this review step exists to catch. Make pulling the full raw text mandatory before drafting any
"real issue" verdict, not optional.

## 4. A flagged setup risk wasn't persisted, so it resurfaced as a surprise failure

Preflight found that internet only worked with cert verification disabled (likely a TLS-intercepting
proxy) and the agent noted it in conversation — but left `environment.yaml`'s `gaps: []` empty instead of
recording it. That same cert issue then caused a real `provenance` tool failure during the run
(`SSL: CERTIFICATE_VERIFY_FAILED`), which had to be explained after the fact instead of warned about in
the plan beforehand.

**Suggested fix:** enforce the documented flow (preflight gaps → scope remarks) more mechanically — e.g.
the scope skill could refuse to proceed without checking `environment.yaml.gaps` is non-trivially filled
in whenever a preflight check had a caveat (like the `-k`-only curl check), rather than leaving it to the
agent's judgment in the moment.

## 5. The default plan was enormous (948 tests, hours) before the user had to intervene

`owasp-llm-scope` doesn't ask "full coverage or a quick smoke test?" up front — it defaults toward full
scope, generates a huge plan, and relies on the user noticing and objecting after seeing the estimate. It
worked here only because the user caught it and asked for the plan to be redone smaller.

**Suggested fix:** add a scope-size question early in `owasp-llm-scope`, especially since this project
already has prior art for it (the exampleco "smoke" assessments from 2026-12-10).

## 6. Minor tool-output inconsistencies caused legitimate user concern

Trivy's `plan()` output (`lib/adapters/trivy.py`) lists its temp image copy without the "(deleted
afterwards)" qualifier that `provenance`/`modelaudit` get in the same plan output, even though Trivy also
cleans up after itself — this is why the user reasonably asked the agent to "remember to delete the
2.7GB." The deeper WSL-virtual-disk-doesn't-shrink caveat is documented in `lib/tools/trivy.yaml`'s
`known_issues` but never surfaced in the plan itself, only in a file an agent has to go dig up.

**Suggested fix:** make the plan output consistent across tools (either all three say "(deleted
afterwards)" or none do), and surface relevant `known_issues` inline in plan output when they affect disk
cleanup expectations, not just in `lib/tools/*.yaml`.

## 7. Smaller mechanical issues

- An `AskUserQuestion` call errored outright because the agent included a question with only one option —
  a free-text-only ask doesn't belong in that tool; should just be asked in plain text.
- The user's typed target name (`not_exampleco`) violated the folder-naming rule (no underscores); the
  agent caught and corrected it, but the question that asked for the name didn't hint at the constraint
  up front, so this will recur with other users.
- `modelaudit --version` fails oddly under the WSL invocation even though
  `python3 -c "import modelaudit; print(modelaudit.__version__)"` works fine (reports `0.2.59`). If a
  future preflight run trusts the `--version` check literally, it will wrongly flag ModelAudit as broken
  on setups like this one.

## What worked well (so it doesn't get "fixed" away)

- The explicit plan-before-run gate did its job — the user caught the oversized plan and the agent
  renegotiated scope/mode/tools together before anything ran.
- Narrowing to `llm03`+`llm10` while keeping both promptfoo modes and the full supply-chain tool set was a
  good, specific trade — 12 tests instead of 948, with no loss of supply-chain coverage.
- Once the right WSL invocation was found, the background run + completion notification + partial-failure
  handling (provenance failed, everything else still built the report) worked cleanly.
- The confirmed-vs-lead distinction held up throughout `owasp-llm-explain`, and the agent correctly
  refused to force a rule-confirmed finding for a real issue that structurally can't be caught by the
  existing oracle/tool_rule mechanisms (see `notes.yaml` in `targets/not-exampleco/assessments/2026-12-15-smoke/`),
  rather than inventing a rule that wouldn't actually work.

## Pointers

Three distilled lessons from this retro are also saved in the agent's cross-session memory (outside this
repo, so they survive even if this file is deleted): the WSL/Docker invocation workaround, the
raw-evidence-before-verdict rule, and the confirm-before-write discipline failure.
