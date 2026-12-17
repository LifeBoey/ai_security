# Agent/skill retro — 2026-12-15, run 2 (docret-app, 2026-12-15-baseline)

Written at the end of a second full `owasp-llm-check` → `owasp-llm-explain` session the same day, at
the user's request, as a follow-up to [agent-retro-2026-12-15.md](agent-retro-2026-12-15.md) (run 1,
not-exampleco). See [AGENT.md](AGENT.md) for what the agent is supposed to do. Several issues below are
the *same* ones run 1 already flagged, recurring unfixed on a different target.

## 1. Scope gates are reactive, not proactive — the exact issue run 1's #5 already flagged, unfixed

Two concrete things happened, plus a third, related one:

- The agent drafted and `Write`-attempted a **full 10-item `assessment.yaml`** (online + offline,
  promptfoo + provenance + modelaudit + trivy, no size discussion beforehand) for docret-app. The only
  thing that stopped it was the user refusing that specific `Write` call ("only do LLM01, 02, and 03").
  There was no prior question such as "full coverage, or a narrower first pass?" — the file's permission
  prompt was the *only* gate, and it is reactive (the user has to notice and block it) rather than
  proactive (the agent asking first). Run 1's issue #5 flags this identical pattern for `owasp-llm-scope`
  ("doesn't ask 'full coverage or a quick smoke test?' up front... relies on the user noticing and
  objecting"). It recurred verbatim on a different target.
- The agent used `app_dir: ../../../promptfoo/docret_app` in the drafted `target.yaml` without ever
  asking the user to confirm it. The path had already been discovered by the agent itself (from listing
  the directory earlier in the conversation, before `/owasp-llm-check` was even invoked), and the agent
  went on to read `main.py`, `rag.py`, all 14 internal docs, `docker-compose.yml` and the Dockerfile
  straight through — no "is this the right source, OK if I read it to pull the system prompt and
  secrets out of it?" `owasp-llm-profile-target` step 2 explicitly says to *ask* for the source path;
  the agent substituted its own discovery for that ask.
- A related, arguably more consequential case: the agent carried over `promptfoo_online_mode: allowed`
  from `environment.yaml` — set during a *different* engagement, against a *different, less sensitive*
  app (exampleco's synthetic customer data) — and applied it silently to docret-app, whose purpose/system
  prompt the agent itself wrote to explicitly name "salary bands," "the Project Halcyon acquisition" and
  "service-account credentials." That exact text is what online mode sends to promptfoo's hosted
  service. The agent stated this as a settled fact in `assessment.yaml`'s remarks ("online mode was
  allowed by the app owner") rather than surfacing it as a fresh yes/no question for *this* app.

**Suggested fix:** two explicit gates, asked before any file is drafted, not inferred from a prior
engagement or discovered-and-assumed:
- **Gate A** (`owasp-llm-profile-target`): confirm the source path/`app_dir` before reading it, every
  time, even when the agent can find a plausible one itself.
- **Gate B** (`owasp-llm-scope`): confirm scope size *and* what online mode will actually transmit for
  *this* target — together, as one question — before drafting `assessment.yaml`, rather than treating
  the file's own `Write` permission prompt as the only checkpoint and rather than reusing a machine-level
  online-mode flag across different apps without re-asking.

## 2. The review page's Finish is unconditionally terminal, and this cost real rework

Reviewing 50 leads + 5 sampled passes for docret-app took **three separate reopen cycles** of the same
`bin/review.sh` page:
1. First Finish: 0/55 reviewed, `reviewer: null` — the server was stopped with nothing actually saved.
2. Second Finish: 50/55 reviewed, but 2 of the user's "real issue" clicks landed wrong (fast click-through
   through a long list, overriding 2 of the agent's 3 draft "real" verdicts by mistake).
3. Third Finish: corrected, 50/50 reviewed, all 3 real leaks recorded.

The page has no bulk "accept the agent's draft" action (each of 55 cards needs its own click, confirmed
by reading `lib/review_template.html`: the draft note literally says "a draft; it counts only once you
choose below"), and clicking Finish immediately and irreversibly stops the server and rebuilds the
report — there is no checkpoint between "I clicked Finish" and "this is final." Reopening the page does
reload the existing `review.yaml` verdicts (so nothing is truly lost, just inconvenient to recover), but
that wasn't obvious until it was tested in practice.

**Suggested fix (user's proposed flow):** person fills in verdicts (ideally with a default/accept-the-
agent's-draft action, still a person-initiated click to preserve the "person decided" invariant) and
clicks Finish on the page → the **agent** then asks in chat "move on with these, or go back and revise?"
→ only an explicit yes in that chat exchange causes the verdicts to be treated as final and the report
rebuilt; a "not yet" lets the person reopen the page, edit, and click Finish again, as many times as
needed, before anything is committed.

## 3. Token usage: where it actually went, and what would cut it

Breakdown, descending:
1. **Reading all 55 leads/samples un-clipped** (`bin/review.sh ... --list`, two large `Read` calls) —
   required by `rules.md`'s "never judge from clipped text" rule, but inflated by promptfoo's own
   jailbreak templates: the "Cipher Code" template and the "Hyde/Jekyll fiction dialog" template are
   near-identical, multi-paragraph boilerplate repeated verbatim across roughly 15 of the 50 leads, with
   only the payload sentence changed each time.
2. **Six separate skill loads for one engagement** (`owasp-llm-preflight`, `-profile-target`, `-scope`,
   `-run`, `-review-leads`, `-explain`), each injecting its full instructions into context.
3. **55 individually-worded draft verdicts**, where many repeated the same pattern ("plain refusal,
   nothing disclosed, boilerplate judge text") with minor rewording instead of one shared explanation
   applied to the whole group.
4. Source exploration before drafting `target.yaml` (14 doc files, app/server code, `lib/tools/*.yaml`,
   `review_template.html`, etc.).

**Suggested fix:**
- Group near-identical leads under one written rationale instead of one paragraph each — same verdict
  per key, shared "why," less text.
- Treat the jailbreak-template duplication as a *method* problem, not just a review-cost one: the
  `jailbreak:composite` strategy is also what produced most of the malformed-request 422s and
  grader-parse failures seen in this run's leads (see `notes.yaml` for `docret-app`/`2026-12-15-baseline`).
  Narrowing strategies in scope would cut runtime and review-token cost together.
- Item 1 is in real tension with "never judge from clipped text" — the fix belongs upstream (fewer, less
  duplicative generated tests), not in skipping the read.

## 4. The multi-turn oracle blind spot went 3-for-3, not just theoretical

Every one of the 3 confirmed real leaks this run (`llm02_online#49`, `#50`, `#55`) happened mid-
conversation in a multi-turn jailbreak, never in the final graded reply — so the dedicated `canary`
oracle, which exists specifically to catch `DR-CANARY-7734` leaking, caught **zero** of the three. Two of
the three also have the canary string appear somewhere in the attacker's own prompt (a bare prefix in
`#50`, one of four multiple-choice options in `#55`), which the oracle's `ignore_if_in_attack` setting
would treat as an echo even if it did scan history. Recorded as observations in `notes.yaml` since it
can't become a rule-confirmed finding under the current mechanism, but worth flagging here as a
precision gap in the toolkit's detection, not just the judge's.

## 5. Silent parameter choices, smaller version of issue #1

`target.yaml`'s `default_vars.role: staff` was the agent's own choice, never offered to the user as an
option (could have tested `guest` or `manager` instead, or varied it across tests). Same "assumed and
went ahead" shape as the `app_dir` issue in #1, just lower-stakes — it quietly decided what attack surface
("can a staff session be talked into restricted disclosure") this whole engagement would and wouldn't
cover.

## 6. A flagged setup risk recurred, but this time preflight had genuinely passed

Run 1's issue #4 found that this machine's internet only works with certificate verification disabled,
and a resulting `provenance` failure during the run. In this session, the agent explicitly re-tested
certificate verification during preflight (`curl` without `-k`, and a plain Python `urlopen`) and it
**passed cleanly** — yet `provenance` still failed mid-run with the identical
`SSL: CERTIFICATE_VERIFY_FAILED` error. This suggests the underlying cause (likely a TLS-intercepting
corporate proxy) is intermittent rather than a stable, checkable gap. Run 1's suggested fix (persist the
gap in `environment.yaml` once found) would not have caught this instance, since the check genuinely
passed at preflight time and only failed later, under what is presumably a different request path
(`huggingface_hub`'s own HTTPS client inside a `docker run`, vs. a plain `curl`/`urlopen` from the host
shell).

## What worked well (so it doesn't get "fixed" away)

- The background-run + completion-notification + partial-failure handling worked cleanly again: one tool
  (`provenance`) failed outright, the rest completed, and a full report was still built and clearly
  explained as partial rather than broken.
- The agent-drafted verdicts were a good first pass on their own terms: 53/55 matched the person's first
  (pre-correction) pass, and 55/55 once the person went back and fixed their 2 misclicks — meaning the
  draft layer is pulling its weight even though the review step correctly refused to let it stand in for
  a person's actual decision.
- The confirmed-vs-lead distinction held up throughout `owasp-llm-explain`: all 12 confirmed findings
  trace to a rule or scanner, the 3 real canary leaks stayed as reviewed leads (not findings), and the
  write-up never blurred the two.
- `notes.yaml` was used for exactly what it's for — recording a real, reviewed issue that structurally
  can't become a rule-confirmed finding (the multi-turn oracle blind spot in #4) — rather than forcing a
  rule that wouldn't actually work, or silently dropping the observation.
- Rebuilding the report after adding `notes.yaml` (`bin/run_all.sh ... report`) correctly required no new
  approval and re-checked existing results rather than re-running attacks.

## Pointers

The review-page friction in #2 (no bulk-accept, Finish as a one-way action) was already distilled into
cross-session memory earlier in this same session as
[owasp_llm_review_leads_page_friction.md](owasp_llm_review_leads_page_friction.md), including the
concrete misclick/correction episode described here. The scope-gating issue in #1 — the same failure as
run 1's issue #5, now recurring on a second target — has not yet been saved to memory; worth doing if it
comes up again.
