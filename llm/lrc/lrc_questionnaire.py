"""A local page for answering control questions (lrc.py questionnaire <folder>).

Reads questionnaire.yaml (written by the lrc-control-review skill), serves one page on localhost, and saves each
answer to questionnaire_answers.yaml as it is given. The page only records what the person says; the skill turns
answers into control statuses afterwards. --export writes the same questions as a Markdown form instead.
"""
import datetime, http.server, json, secrets, signal, sys, threading
from pathlib import Path

import yaml

import lrc
from lrc_assessment import folder, read, short

HERE = Path(__file__).resolve().parent
ANSWERS = {"yes": "Yes", "partly": "Partly", "no": "No", "not_applicable": "Doesn't apply", "unknown": "Don't know"}


def questions(d):
    doc = read(d, "questionnaire.yaml")
    if not doc or not doc.get("questions"):
        sys.exit("questionnaire.yaml is missing or has no questions (ASSESSMENT_FORMAT.md shows its format)")
    meta, *_, ctrls = lrc.load()
    out, seen = [], set()
    for q in doc["questions"]:
        c = ctrls.get(q.get("id"))
        if not c or not q.get("question"):
            sys.exit(f"questionnaire.yaml: {q.get('id')}: unknown control, or no question")
        if q["id"] in seen:
            sys.exit(f"questionnaire.yaml: {q['id']} appears twice")
        seen.add(q["id"])
        out.append({"id": q["id"], "short": short(q["id"]), "title": c["title"], "level": c["level"], "kind": c["kind"],
                    "question": " ".join(str(q["question"]).split()), "context": " ".join(str(q.get("context") or "").split()),
                    "evidence_hint": " ".join(str(q.get("evidence_hint") or "").split())})
    order = list(meta["control_kinds"])
    return sorted(out, key=lambda q: (order.index(q["kind"]), q["id"])), meta["control_kinds"]


def load_answers(d):
    doc = read(d, "questionnaire_answers.yaml") or {}
    return {"submitted": False, "answered_by": "", "submitted_on": "", "answers": {}, **doc}


def save_answers(d, doc):
    head = "# Answers given on the questionnaire page (lrc.py questionnaire). The person's words; don't edit by hand.\n"
    tmp = d / ".questionnaire_answers.tmp"
    tmp.write_text(head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    tmp.replace(d / "questionnaire_answers.yaml")


def summary(qs, doc):
    n = {k: 0 for k in ANSWERS}
    for q in qs:
        a = (doc["answers"].get(q["id"]) or {}).get("answer")
        if a:
            n[a] += 1
    return {**n, "unanswered": len(qs) - sum(n.values()), "total": len(qs),
            "with_evidence": sum(bool((doc["answers"].get(q["id"]) or {}).get("evidence")) for q in qs)}


def export(arg):
    d = folder(arg)
    qs, kinds = questions(d)
    out = [f"# Control questions: {d.name}\n", "For each question, write yes, partly, no, doesn't apply or don't know, then the details "
           "and any evidence (a link, document or config extract).\n", "**Answered by:** \n"]
    kind = None
    for q in qs:
        if q["kind"] != kind:
            kind = q["kind"]
            out.append(f"\n## {kind.replace('pre_release', 'pre-release').replace('_', ' ').capitalize()}\n")
        out.append(f"### {q['short']} {q['title']}\n\n{q['question']}\n" + (f"\n{q['context']}\n" if q["context"] else "")
                   + (f"\nEvidence that would help: {q['evidence_hint']}\n" if q["evidence_hint"] else "")
                   + "\n- Answer: \n- Details or reason: \n- Evidence: \n")
    (d / "controls_questionnaire.md").write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {d / 'controls_questionnaire.md'} ({len(qs)} questions)")


def serve(arg, port=8770):
    d = folder(arg)
    qs, kinds = questions(d)
    ids = {q["id"] for q in qs}
    token, lock = secrets.token_urlsafe(16), threading.Lock()
    tpl = (HERE / "questionnaire_template.html").read_text(encoding="utf-8")
    text = lambda x, n=4000: str(x or "")[:n]

    def page():
        with lock:
            doc = load_answers(d)
        data = {"assessment": d.name, "token": token, "questions": qs, "answers": doc["answers"], "choices": ANSWERS,
                "answered_by": doc["answered_by"], "kinds": {k: v.get("meaning", "") for k, v in kinds.items()}}
        return tpl.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            b = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def _local(self):
            """Refuse other host names, so another site can't reach this page by pointing its own name at localhost."""
            return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")

        def do_GET(self):
            if not self._local():
                return self._send(403, '{"error":"local only"}')
            if self.path.split("?")[0] == "/":
                return self._send(200, page(), "text/html")
            self._send(404, '{"error":"not found"}')

        def do_POST(self):
            # A custom header can't be sent from another site without a preflight, which this server never grants.
            if not self._local() or self.headers.get("X-Questionnaire-Token") != token:
                return self._send(403, '{"error":"bad token"}')
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1_000_000)) or b"{}")
                assert isinstance(body, dict)
            except (ValueError, AssertionError):
                return self._send(400, '{"error":"bad request"}')
            now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            if self.path == "/api/save":
                items = body.get("answers")
                if not isinstance(items, dict) or not set(items) <= ids or not all(
                        isinstance(a, dict) and a.get("answer") in (None, "", *ANSWERS) for a in items.values()):
                    return self._send(400, '{"error":"unknown question or answer"}')
                with lock:
                    doc = load_answers(d)
                    for k, a in items.items():
                        new = {"answer": a.get("answer") or "", "details": text(a.get("details")), "evidence": text(a.get("evidence"))}
                        if any(new.values()):
                            doc["answers"][k] = {**new, "at": now}
                        else:
                            doc["answers"].pop(k, None)
                    doc["submitted"] = False
                    save_answers(d, doc)
                return self._send(200, '{"ok":true}')
            if self.path == "/api/submit":
                who = text(body.get("answered_by"), 200).strip()
                if not who:
                    return self._send(400, '{"error":"Enter your name first."}')
                with lock:
                    doc = load_answers(d)
                    doc.update(submitted=True, answered_by=who, submitted_on=now)
                    save_answers(d, doc)
                n = summary(qs, doc)
                self._send(200, json.dumps({"ok": True, "summary": n}))
                print("QUESTIONNAIRE_SUBMITTED " + json.dumps(n), flush=True)
                return
            self._send(404, '{"error":"not found"}')

    httpd = None
    for p in range(port, port + 20):
        try:
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", p), H)
            break
        except OSError:
            continue
    if httpd is None:
        sys.exit(f"no free port in {port}-{port + 19}")
    print(f"{len(qs)} questions. Answers are saved as they are given.", flush=True)
    print(f"QUESTIONNAIRE_URL http://localhost:{httpd.server_address[1]}/", flush=True)

    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    print("QUESTIONNAIRE_CLOSED", flush=True)
