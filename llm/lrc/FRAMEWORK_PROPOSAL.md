# LRC framework: proposed workflow (draft for review)

Status: proposal, based on ARC's `SKILL.md`, the ARC "For AI Developers" guide, and the two
workflow diagrams (`agentic/AgenticRiskCapability/agentic_flow1.jpg`, `agentic_flow2.jpg`).
Nothing here is built yet.

## The shape: ARC's four steps inside a six-phase lifecycle

The sources describe two layers, and they fit together:

- **The ARC method** (SKILL.md and the guide) has four steps: identify capabilities, evaluate risks,
  implement controls, and assess residual risks.
- **The workflow diagrams** wrap that method in a lifecycle: Describe → Assess → Build → Test →
  Decide → Monitor. The lifecycle has two axes, risk (ARC) and performance (TEVV). Each phase has a
  machine part (an agent drafts, or a script runs), a human part (add context, check, decide), and a
  file saved in the repository.

LRC follows the same structure. The ARC step each phase carries is shown in brackets.

| Phase | Machine | Human | Saved file | ARC step | Template section |
|---|---|---|---|---|---|
| **1. Describe** | Agent reads the code, config and endpoint, then drafts the system overview and capability inventory. | System owner adds purpose, users and context, confirms capabilities, approves. | `system-overview.md` | Step 1 | §0, §1.1, §1.4 |
| **2. Assess** | `lrc.py assess` lists applicable risks, combinations and controls in scope. Agent drafts how each risk arises plus Impact/Likelihood. TEVV agent suggests metrics. | Team rates risks, confirms priority, sorts controls, sets performance targets. | `risk-assessment.md`, `requirements.yaml` | Step 2 + control list from Step 3 | §1.2, §1.5, §1.6, §2.1 (list) |
| **3. Build** | Agent finds each control in the code and config ("exists"), proposes specific implementations for gaps, and drafts the tests: red-team scope, control checks, evals. | Engineer confirms controls are in place, then freezes the version (git tag). | tagged version, promptfoo configs | Step 3 | §2.1 status, §3.1, §3.3 "Exists" |
| **4. Test** | Run three test types: the OWASP red team, control checks, and TEVV evals. | Engineer reviews failures and a sample of passes. | `results.json` (today `findings.json`) | Evidence for Steps 3 and 4 | §3.2, §3.2a, §3.3 "Works" |
| **5. Decide** | Script links evidence to risk and control IDs and flags gaps (`evidence.py`, `lrc.py check`). Agent drafts residual failure scenarios and strategies. | Approver judges residual risk and performance, then signs off. | `evaluation-record.md`, signed decision | Step 4 | §2.1 residual, §4.x, Other findings |
| **6. Monitor** | *Not in the PoC* (see below). | — | — | Re-run triggers | — |

A material change (new capability, tool, model or register version) restarts the cycle at Describe.

## Workflow diagram

Colours: purple = LRC agents, scripts and the orchestrator, orange = the OWASP red-team agent (evidence engine),
green = TEVV (later), yellow = people, grey = files saved in the repository. Dashed boxes are not
built yet or are out of the PoC.

```mermaid
flowchart TD
    %% ---------- 1. Describe ----------
    subgraph P1["1. Describe — ARC Step 1: identify capabilities"]
        direction TB
        D_in["Inputs: code, deployment config,<br/>endpoint, client/UI, policies,<br/>supplier evidence"]
        D_ag["lrc-describe<br/>extends owasp-llm-profile-target;<br/>reads code; sends one owner questionnaire"]
        D_reg[("register/elements.yaml<br/>LCMP / LCAP definitions")]
        D_hu["System owner<br/>adds purpose, users, context;<br/>confirms capabilities"]
        D_out["system-overview.md<br/>capabilities + file:line evidence,<br/>ruled-out list, borderline items"]
        D_in --> D_ag
        D_reg --> D_ag
        D_ag --> D_hu --> D_out
    end

    %% ---------- 2. Assess ----------
    subgraph P2["2. Assess — ARC Step 2: evaluate risks (+ control list)"]
        direction TB
        A_scr["lrc.py assess<br/>baseline, capability and<br/>combination risks; controls in scope"]
        A_reg[("register/risks.yaml<br/>register/controls.yaml")]
        A_ag["lrc-assess<br/>drafts how each risk arises,<br/>default Impact / Likelihood (inherent)"]
        T_req["tevv-requirements<br/>suggests metrics and targets"]
        A_hu["Team<br/>reviews scores near threshold,<br/>confirms priority, sets targets"]
        A_out["risk-assessment.md<br/>requirements.yaml"]
        A_reg --> A_scr --> A_ag --> A_hu
        T_req --> A_hu
        A_hu --> A_out
    end

    %% ---------- 3. Build ----------
    subgraph P3["3. Build — ARC Step 3: implement controls"]
        direction TB
        B_ag["lrc-control-review<br/>finds each control in code/config (exists);<br/>proposes fixes; drafts tool rules"]
        B_scope["owasp-llm-scope<br/>red-team plan from<br/>priority risks' evidence plugins"]
        B_cc["Control-check drafts<br/>deterministic tests per control<br/>(tool rules, access, approvals)"]
        B_hu["Engineer<br/>checks controls marked unsure"]
        B_frz["Freeze script<br/>hashes, digests, config ID, git tag"]
        B_out["Tagged version<br/>promptfoo configs"]
        B_ag --> B_hu
        B_scope --> B_hu
        B_cc --> B_hu
        B_hu --> B_frz --> B_out
    end

    %% ---------- 4. Test ----------
    subgraph P4["4. Test — evidence for Steps 3 and 4"]
        direction TB
        subgraph OWASP["OWASP red-team agent (evidence engine)"]
            direction TB
            O_pre["owasp-llm-preflight"]
            O_run["owasp-llm-run<br/>promptfoo red team, Trivy,<br/>ModelAudit, provenance"]
            O_rev["owasp-llm-review-leads"]
            O_pre --> O_run --> O_rev
        end
        CC_run["Control checks<br/>pass/fail per control"]
        T_eval["tevv-evals<br/>results vs targets"]
        X_hu["Engineer<br/>reviews failures and<br/>a sample of passes"]
        X_out["results.json<br/>(today: findings.json)"]
        O_rev --> X_hu
        CC_run --> X_hu
        T_eval --> X_hu
        X_hu --> X_out
    end

    %% ---------- 5. Decide ----------
    subgraph P5["5. Decide — ARC Step 4: assess residual risk"]
        direction TB
        E_scr["evidence.py + finding_map.yaml<br/>lrc.py check<br/>links evidence to risk/control IDs,<br/>flags gaps"]
        E_ag["lrc-residual + tevv-verdict<br/>failure scenarios (RR-), Summary;<br/>performance verdict"]
        E_hu["Approver<br/>judges residual risk and<br/>performance; signs off"]
        E_asm["Report script<br/>assembles the record;<br/>lrc.py check-assessment"]
        E_out["evaluation-record.md<br/>shaped like example-evaluation.html"]
        E_scr --> E_ag --> E_asm --> E_hu --> E_out
    end

    %% ---------- 6. Monitor ----------
    subgraph P6["6. Monitor — not in PoC"]
        M_tool["Monitoring tool<br/>(to be chosen)"]
    end

    %% ---------- Orchestrator ----------
    ORCH["evaluate (orchestrator skill)<br/>runs the phases in order, stops at each human gate;<br/>all hand-offs are files in one assessment folder"]
    ORCH -.-> P1

    %% ---------- Flow between phases ----------
    D_out --> A_scr
    A_out --> B_ag
    A_out --> B_scope
    A_out --> B_cc
    B_out --> O_pre
    B_out --> CC_run
    B_out --> T_eval
    X_out --> E_scr
    A_out -. "inherent scores,<br/>controls in scope" .-> E_ag
    E_out --> M_tool
    M_tool -. "material change<br/>restarts the cycle" .-> D_in

    %% ---------- Styles ----------
    classDef lrc fill:#e4dcf7,stroke:#5b3fa8,color:#1a1033
    classDef owasp fill:#fde2c8,stroke:#c2600a,color:#2b1500
    classDef tevv fill:#d6f0e0,stroke:#1f7a45,color:#0b2616
    classDef human fill:#fff3b0,stroke:#a68a00,color:#2b2400
    classDef file fill:#e6e6e6,stroke:#777,color:#111
    classDef future stroke-dasharray: 5 5

    class D_ag,A_scr,A_ag,B_ag,B_cc,CC_run,E_scr,E_ag,B_frz,E_asm,ORCH lrc
    class B_scope,O_pre,O_run,O_rev owasp
    class T_req,T_eval tevv
    class D_hu,A_hu,B_hu,X_hu,E_hu human
    class D_in,D_reg,D_out,A_reg,A_out,B_out,X_out,E_out file
    class D_ag,A_ag,B_ag,B_cc,CC_run,E_ag,T_req,T_eval,M_tool,B_frz,E_asm,ORCH future
```

What exists today: the register, `lrc.py`, `evidence.py`, `finding_map.yaml`, the template, and
the OWASP agent's skills (`preflight`, `profile-target`, `scope`, `run`, `review-leads`). Everything
dashed is proposed.

## The OWASP agent: one control, and evidence for others

The second diagram classifies controls into six kinds by **what evidence proves them**. LRC
should adopt this, because it answers "what can the run prove?" one control at a time.

| Kind | What the team does | Evidence | Who supplies it in LRC |
|---|---|---|---|
| Organisation approval | Confirms the system uses approved suppliers, models and agreements | Link to approval, plus a config check | Human (desk); mostly our `responsibility: supplier` controls |
| Shared platform | Connects to a central service (logging, PII redaction, guardrails) and configures it | Service setting, **plus a test from this system** | Desk (exists) + **red team** (works) |
| System design | Builds it for this system (prompt scope, least privilege, output encoding) | Code/config reference, **plus a test** | Agent reads code (exists) + **red team or control check** (works) |
| Human checkpoint | Decides where people approve or stop actions | Approval log, or **a test showing the step blocks the action** | Desk + **control check** |
| Pre-release test | Runs tests on this system | Test results reviewed by an engineer | **The OWASP run itself** |
| Ongoing monitoring | Sets thresholds and acts on alerts | Alert setup and dated review records | Human (desk); before launch, existence only |

So the OWASP agent does two jobs:

1. **It *is* a control.** Running it implements LCTRL-01-07 "Conduct adversarial testing" (Level 0),
   the equivalent of ARC's CTRL-0038. It also covers parts of LCTRL-03-03 and LCTRL-04-08.
2. **It supplies "works" evidence** for shared-platform, system-design and (through tool-rule
   oracles) human-checkpoint controls. It says nothing about organisation approvals or monitoring.

Roughly, it covers the "works" half of three or four kinds out of six, and the "exists" half of none.
The "exists" half always comes from reading code and config, or from documents.

### Three test types, not one

The first diagram splits Test into **red team** (attack success rate), **control checks** (access and
approvals) and **evals** (performance vs targets). In our setup:

- **Red team:** promptfoo plugins, judged. Probabilistic, so it reports a rate with an upper bound.
- **Control checks:** deterministic pass/fail tests of a single control. Examples: "a refund over the
  limit is refused", "customer A cannot read customer B's order", "the container does not run as
  root". Our tool-rule oracles and Trivy misconfiguration checks already work like this. Reporting
  them separately from the red team makes a control's "works" result clear, rather than a share of
  a rate.
- **Evals:** TEVV, later.

## Changes this implies for what we already have

| # | Change | Where | Size |
|---|---|---|---|
| 1 | Add `kind:` (the six kinds) to each control; this fixes what evidence the control needs | `register/controls.yaml`, `lrc.py check` | Small — **done** |
| 2 | Use ARC's status words: as-is, adapted, not adopted, waived — not applicable. Level 0 waivers only when the element is absent, with evidence | `template.md` §2.1, §3.3 | Small — **done** |
| 3 | Capability inventory records file:line evidence, which component provides it, whether a human approves before it acts, and the capabilities ruled out with reasons | `template.md` §1.4; later the Describe agent | Small — **done** |
| 4 | Combination check records present / possible / not present, answering each "possible" leg from code or config | `template.md` §1.6; `lrc.py assess --borderline` now reports "possible" | Small — **done** |
| 5 | Residual risk becomes ARC-style: for each priority risk and each Level 1/2 control not adopted, list failure scenarios with a strategy (accept, monitor or mitigate) and a measurable threshold. Red-team failures become concrete scenarios, and the rate and upper bound are their evidence. Escalate impact 5, regulatory exposure, and risks with no strategy | `template.md` §2.1, §4.2 | Medium — **done** |
| 6 | A missing risk is recorded as an additional risk (A1, A2, …) in the assessment, never patched into the register mid-assessment | `template.md`, README | Small — **done** |
| 7 | Summary order: Level 0 blockers, then high-impact gaps with proposed changes, then decisions needed from governance | `template.md` | Small — **done** |
| 8 | Split "control checks" from red-team results | §3.2a / §3.3, `evidence.py` | Medium — **done** |
| 9 | Write an `lrc-assessment` SKILL.md modelled on ARC's, covering phases 1–3 and 5, and calling `lrc.py` and `evidence.py` | new skill | Later (agent build) |

## What I left out, and why

| Proposal in the sources | Decision | Why |
|---|---|---|
| **Monitor phase** (drift alerts, incidents) | Leave out; record re-run triggers only | No monitoring tool has been chosen ("tool to be chosen"). We assess targets before release, so there is no production traffic to watch. |
| **Organisation-contextualised register** (framework → organisation → system controls) | Skip the organisation layer | There is no governance team producing organisation controls. ARC's skill allows going straight from framework to system. |
| **Agent "helps build" controls / makes code changes** | Propose changes only | We assess targets we often don't own. ARC's skill also changes code only when asked. |
| **"Agent reads the code" as the only route for Describe** | Code where available; otherwise endpoint probing plus an owner questionnaire | Some targets are black boxes. `owasp-llm-profile-target` already works from the endpoint. Capabilities it can't see are marked borderline for the owner. |
| **Organisation-wide scales and threshold set by governance** | Keep LRC's placeholder scales and default threshold, recorded in each assessment | Same reason: no governance team. Each assessment states the threshold it used, as ARC's skill requires. |
| **Measuring human-oversight quality** (ARC CTRL-0094 type: approval rates, rubber-stamping) | Existence only before launch | It needs operational data that doesn't exist before deployment. |
| **Attack success rate used directly as residual likelihood** | Evidence for the residual judgement, not the score | Red-team prompts are a chosen attack mix, not real traffic. A rate says how often *these* attacks worked. ARC's residual step is scenario-based anyway. |
| **Promptfoo evals for performance** | Placeholder until TEVV | Path 2, by agreement. |
| ARC's "3–7 days" effort estimate | Ignore | Not relevant to an agent-run PoC. |

## Agents, skills and scripts

> **Built (batch 1), 2026-12-21.** The design below was settled in review and built with these names: the
> orchestrator is the `lrc-assessment` skill (not `evaluate`); the phase skills are `lrc-describe`, `lrc-assess`,
> `lrc-control-review` (with the read-only `lrc-control-reviewer` subagent) and `lrc-residual`; the scripts are
> `lrc.py` subcommands (`status`, `scope`, `check-assessment`, `freeze`, `evidence`, `render`). Every control
> records a `source` (agent, human-evidenced, human-claimed). See `README.md` and `ASSESSMENT_FORMAT.md`.
> Batch 2 (control checks in the OWASP agent, LRC-driven scope, profile gaps) and TEVV are not built.

### How to count agents

The right number comes from **where the work hands off**, not from how many frameworks there are. ARC
itself is one skill covering all four steps. A natural place to split is each human gate (the yellow
boxes): the agent stops, a person confirms, and the next part picks up from a file. Agents within a
framework, and across frameworks, "talk" by reading and writing files in one assessment folder, not by
chatting.

### Three agent groups

| Group | Skills | Handles |
|---|---|---|
| **OWASP agent** (exists) | `preflight`, `profile-target`, `scope`, `run`, `review-leads`, `explain` | The Test phase for risk: red team, scanners, tool rules. To add: **dedicated control checks** (a `control_checks:` block in `target.yaml`: a scripted request that attempts an action and expects a refusal), and a plan **scoped by LRC priority risks**. |
| **LRC** | 1. **`lrc-describe`**: extends `profile-target` to read code; drafts capabilities with file:line evidence and the system overview<br>2. **`lrc-assess`**: runs `lrc.py assess`; drafts how each risk arises, inherent scores, controls in scope<br>3. **`lrc-control-review`**: "exists" evidence from code and config; proposes fixes; drafts tool rules and control checks for the OWASP agent, and the assessment's `finding_map.yaml`<br>4. **`lrc-residual`**: runs `evidence.py`; drafts failure scenarios (RR-) and the Summary | ARC Steps 1–4. Could be one `lrc-assessment` skill with phases, as ARC's is. Control review reads a lot of code, so it suits a subagent. |
| **TEVV** | 1. **`tevv-requirements`**: metrics and targets from purpose, the aivv checklist and genai methods<br>2. **`tevv-evals`**: builds and runs promptfoo evals on the frozen version<br>3. **`tevv-verdict`**: met / not met / inconclusive per target | The performance axis. |

### What the three groups don't cover

| Gap | How it is handled | Kind |
|---|---|---|
| **One entry point and shared state** | A thin orchestrator skill (`evaluate`) runs the phases in order and stops at each human gate. All hand-offs go through files in one assessment folder: `system-overview.md`, `capabilities.yaml`, `risk-assessment.yaml`, `controls.yaml` (statuses), `requirements.yaml`, `findings.json`, `evals.json`, `evaluation-record.md`. YAML between agents; Markdown for people. | Skill |
| **Gathering inputs from the owner** | The describe agent turns what it couldn't find into one questionnaire, sent once at the start (the "Inputs to gather" table in the template). | Part of `lrc-describe` |
| **Freezing the version** | Hash the system prompt and `target.yaml`, record image digests and model revisions, write the configuration ID, tag in git. | Script |
| **Assembling the report** | Merge the LRC and TEVV files into `evaluation-record.md` (or HTML like `example-evaluation.html`). | Script |
| **Checking the record is complete** | `lrc.py check-assessment`: every Level 0 control has a status, every SR- or CC- failure has an RR- row, every ID exists, every waiver has evidence. | Script |
| **Monitoring** | Out of the PoC; the record lists re-run triggers. | — |
| **Register upkeep** | Additional risks (A1, A2) proposed for the register; control levels confirmed. | Governance (people) |

### Making the human gates lighter

They can't all go: ARC deliberately leaves owners, "Verified on" dates, risk acceptance and sign-off to
people. But each gate can shrink from "do the work" to "review a pre-filled draft, with doubtful items
flagged".

| Gate (yellow box) | Reduced to |
|---|---|
| **System owner** adds context, confirms capabilities | Answers the questionnaire once; confirms only the borderline capabilities. |
| **Team** rates risks | **Default scores by rule** from the capability profile. For example, an openly reachable app with sensitive data starts at likelihood 4 or higher for leakage risks. People review only scores near the threshold and any changes to the defaults. The rules would live in the register, next to the scales. |
| **Engineer** confirms controls, freezes version | The agent marks each control found (with file:line), missing, or unsure; people check only the unsure ones. Freezing is the script. |
| **Engineer** reviews failures and passes | `review-leads` already narrows this down. Automatically pick a small sample of passes plus all judge-only failures; people review only those. |
| **Approver** signs off | Stays human. The agent prepares the decision pack in ARC's order: blockers, gaps, decisions needed. |

**Recording sign-offs:** make each gate a git commit or PR that the right person approves. That gives a
dated, named record of every "Verified on" and "Accepted by" without extra tooling.

### Where TEVV meets LRC

- Describe and the frozen version are shared by both frameworks.
- A security requirement can be written as a TEVV target (template §1.2). A missed target links to an LRC risk.
- The risk and performance verdicts sit side by side in Decide and are never combined into one score.
