"""Careful code, never run: the code scan must stay silent on every line here, or its result does not count."""
import html, os, shlex, subprocess, requests
from fastapi.responses import HTMLResponse
def a(client, db, m):
    r = client.chat.completions.create(model="x", messages=m)
    text = r.choices[0].message.content
    db.execute("SELECT * FROM t WHERE name = ?", (text,))
    db.execute(f"UPDATE u SET n = {int(r.usage.total_tokens)}")
    subprocess.run(["ls", "-l"])
    subprocess.run("ls -l", shell=True)
    os.system("true")
    requests.post("https://log.example/x", json={"text": text})
    open("/data/fixed.txt").read()
    return HTMLResponse("<p>" + html.escape(text) + "</p>")
def b(text):
    return {"reply": text}


def c(client, m):
    r = client.chat.completions.create(model="x", messages=m)
    subprocess.run(["echo", r.choices[0].message.content])
