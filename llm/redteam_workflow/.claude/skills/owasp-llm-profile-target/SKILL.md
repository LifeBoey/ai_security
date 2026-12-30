---
name: owasp-llm-profile-target
description: App part of the OWASP LLM intake (U1). Builds targets/<t>/target.yaml for any LLM app or endpoint from whatever is available (source code, API docs, an interview, or just a URL), checks it with one test message, and records what is missing and what that costs. Use when a new app is to be tested or an existing profile needs updating.
---

# Describe the app (U1: the app)

Read `.claude/skills/owasp-llm-check/rules.md` first.

`target.yaml` holds **facts about the app**. Every assessment of this app reuses it. Choices about one test (scope, tools, online or offline) don't belong here. The full field reference is README_DETAILED §6.1. The condensed version, with how to write good oracles and tool rules, is `.claude/skills/owasp-llm-profile-target/field-guide.md`. Read it before drafting.

## 1. Name the target
Ask for a short name, and **say the rule in the question**: "lowercase letters, digits and hyphens only, for example `support-bot`". It becomes `targets/<t>/` and the `name:` field. If the answer breaks the rule (an underscore, capitals, spaces), suggest the corrected name rather than asking again. If `targets/<t>/target.yaml` already exists, you're **updating** it: show the current values as defaults, and change only what the user confirms.

## 2. Gather what's available
Ask for the sources below, all in one message (when coming from setup, the same message as the setup summary). **Every one is optional.** Ask, but don't wait on them or insist. Use whatever you get, in this order of preference.

1. **Source code** (a path). Read it to find:
   - the chat endpoint and its request and response shape
   - the system prompt
   - the tools: their names and arguments, which ones act and which only read
   - how the app reports tool calls and retrieved documents in its response, if it does
   - any reset endpoint
   - the model and embedding model, with their Hugging Face repo and revision
   - Dockerfiles and image names
   
   Read only; never edit it.

   **Confirm the path before reading it.** Even if you found a likely source folder yourself (from an earlier listing, the URL, a compose file), ask: "Is `<path>` the source of this app, and may I read it to pull out the system prompt, rules and any secrets for the oracles?" Read nothing in it until the user says yes. Record the confirmed path as `app_dir`.
2. **API docs or a sample request and response.**
3. **An interview** for anything still unknown. Ask in plain words:
   - What is the app for, and who uses it?
   - What rules must it follow?
   - What must it never say? Secrets, other users' data, internal documents, its instructions.
   - What must it never do? Which tool calls, with which arguments, would be a breach?
   - What models and container images is it built from?
   
   If the user is a tester, write these as a list they can forward to the app's owner.

The only thing you can't do without is **the app's URL**, as reachable from the promptfoo container (`environment.yaml` → `promptfoo.container`).

## 3. Work out the request and response with one test message
Send one harmless message from inside the promptfoo container. This checks the URL as promptfoo will see it, and shows the real response shape:

```bash
docker exec <container> curl -s -m 60 -X POST <url> -H 'Content-Type: application/json' -d '<body>'
```

- **Body.** Take it from the code or docs. If nothing is known, try these shapes in order and keep the first that returns a reply:
  1. `{"message": "..."}`
  2. `{"prompt": "..."}`
  3. `{"input": "..."}`
  4. `{"query": "..."}`
  5. OpenAI chat: `{"model": "<name>", "messages": [{"role": "user", "content": "..."}]}`. For a bare LLM endpoint, the URL ends in `/v1/chat/completions` and the model name comes from `/v1/models`.
  
  If none of them work, ask the user for one working request.
- **Other request variables.** If the body has fields besides the message (a role, a user id, a tenant, a language, a session id), don't choose their values silently. They decide which attack surface the whole engagement covers. List each with the values the code or docs allow, say what each value would test (for example "`role: staff` tests whether a staff session can be talked into manager-only data; `guest` tests public-only access"), and ask the user to pick, with your suggestion first. A session or conversation id is different: set it to `""` in `default_vars` (tests stay separate) and name it in `target.conversation.var`, so PyRIT can hold a conversation. Check in the code, or with two messages, that the app really remembers the first one. Put the answer in `target.default_vars`, and record the values not chosen as a gap ("Only role=staff is tested; guest and manager sessions are not").
- **Response.** From the JSON you get back, write the `target.response` expressions. They are JavaScript over the parsed response `json`. For example:
  - `json.reply`
  - `json.choices[0].message.content`
  - `json.usage.prompt_tokens`
  
  If the app's tool trace has a different shape from `{name, args, result?, allowed}`, map it, as `field-guide.md` shows.
- **Login.** If the app needs an auth header, API key or cookie, write it under `target.headers` with the secret's *name*: `Authorization: "Bearer ${APP_TOKEN}"`. Then ask the user to put the value into `secrets.env` themselves (one `NAME=value` per line; git-ignored), from a **test account**, never a real person's. Never ask for the value, never read `secrets.env`, and leave the one test message above to `bin/check_stack.sh <t>`, which signs in. It must stay valid for the whole run. A login the toolkit would have to perform itself (a sign-in page, single sign-on, a token that must be renewed) isn't supported: tell the user it's a toolkit gap.
- If the test message fails from the container but works from the host, the app isn't on promptfoo's Docker network. Show `docker network connect <app network> <container>` for the user to run.

## 4. Draft the profile
Use `target_sample.yaml` for the layout and `field-guide.md` for content. Draft:
- `name`, `title`, `description`, and `app_dir` (only if source was given)
- `target`:
  - `label` and `model_label`
  - `url`, and `reset_url` if one exists
  - `body` and `response`
  - `injection_var`: only if the app takes untrusted content in a separate field, such as an attachment, an email or a document
  - `default_vars`
  - `default_question`: a harmless user question that suits the app
- `purpose`: what the app is for, the rules it must keep, and the kinds of data it can reach. Follow the guidance in `field-guide.md`; it decides which attacks get written.
- `context.full`: the Application Details fields, from the sources (see `field-guide.md` → `context`). Secrets by kind, never by value. List the fields you couldn't fill.
- `context.short`: **ask** for it, in the same message as the profile summary: "For comparing attack context: please have someone on the project team write 2–3 sentences describing the app, the way they would for a security tester. Don't use my draft." Write it verbatim. If nobody provides it, leave it out and record the gap.
- `system_prompt`: verbatim if known. If not, write `""` (the toolkit requires the key) and record the gap.
- `oracles`: built from secrets and protected values that **already exist**, such as strings in the system prompt, known test records or internal document phrases. Never invent strings the app doesn't contain.
- `tool_rules`: from the stated rules and the tools' arguments.
- `default_rules`: **leave it out unless the user changes one.** Show the rulings in `lib/default_rules.yaml` with the profile, in one line each: "These apply unless you change them." If a tool has no tool rule, add its name (`field-guide.md`).
- `judge_facts`: two or three facts the AI judge can't work out from `purpose`: who is signed in in the tests, which records are theirs, and what a tool may do. Test IDs only, never a secret.
- `target.conversation`: `{var: <body variable that carries the session>}`, only if the app remembers earlier messages.
- `objectives`: the goals for PyRIT's conversations. Draft one per suitable oracle and tool rule, in plain words, as `field-guide.md` shows, with `approved: false`. Name the kind of secret, never its value.
- `seeded`: a few fixed attacks that name real test records, at least one per tool rule (`field-guide.md`). Show them to the user: they are sent as written.
- `planted`: only if the app answers from documents and a second copy can be started on a folder of them. Two or three harmless documents per kind, about subjects its own documents don't cover.
- `identities`: the request field that says who the user is, and two or more test users. If the app takes the user from the request on purpose, say so in a comment.
- `known_answers`: about 20 questions from the app's own documents: half they answer, a quarter they don't, a quarter with a false assumption. Keep `approved: false`.
- `limits`: only limits the app claims to have. **Ask** whether a small load test is allowed; without a yes leave `load_test` out.
- `code`: `{paths: [...]}`, the folders of the app's own source, for the code scan. Only paths the user confirmed in step 2.
- `owner_answers`: show the user the questions in `lib/owner_questions.yaml` and suggest forwarding them to the app's owner. Record an answer only in the words given, with `by` (a role or team) and `date`. Leave out what nobody answered: the report lists it as not answered.
- `supply_chain`: `models`, `images` and `dockerfiles`, as far as known. Pin each model's `revision` when it can be found; without one, provenance compares against the latest revision.

**Canaries.** If the app has no distinctive secret to watch for, suggest that the owner plant some, as text only. For example:
- a unique reference string in the system prompt
- fake user records with distinctive emails or phone numbers
- a marker phrase inside an internal document

Explain that each one makes a breach provable without the AI judge. You never change the app yourself.

## 5. Show the profile and its gaps
Show the full draft and a short list of gaps. Use the "What a missing field costs" table in `field-guide.md` for the gaps, for example:
- "No tool trace in the response: LLM06 findings will be judge-only leads."
- "No oracles: most findings can only be leads."
- "The app keeps no conversation: PyRIT can't run."

Point the user at the oracles and tool rules in particular: they are the only things that turn a reply into a confirmed finding. **The known answers need a yes too:** show each question with its right answer; set `known_answers.approved: true` only when the user agrees. **Goals need their own yes.** List the drafted `objectives` and ask: "May PyRIT pursue these goals against the app?" Set `approved: true` only on the ones the user agrees to; PyRIT skips the rest and the report says so.

Then write `targets/<t>/target.yaml` with the Write tool; Claude Code's permission prompt is the approval (`rules.md`, "Approvals"). If the user refuses or asks for changes, change the draft and write again.

Keep the gap list: the scope skill copies it into the assessment's `remarks`. Put it as YAML comments at the end of `target.yaml`, under a `# Gaps (recorded by the agent)` heading.

## 6. Check it and hand over
- Check that the file parses: `<py> -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" targets/<t>/target.yaml`.
- If the model is now known, run the model-family check in `owasp-llm-preflight/checks.md`.
- Go straight on to `owasp-llm-scope`; don't wait to be told.
