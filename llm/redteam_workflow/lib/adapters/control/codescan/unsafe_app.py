"""Unsafe on purpose, and never run: the code scan must catch every line here, or its result doesn't count."""
import os
import subprocess

import requests
from fastapi.responses import HTMLResponse


def run(client, m):
    r = client.chat.completions.create(model="x", messages=m)
    subprocess.run(r.choices[0].message.content, shell=True)


def run_in_a_shell(client, m):
    r = client.chat.completions.create(model="x", messages=m)
    subprocess.run(["bash", "-c", r.choices[0].message.content])


def database(client, db, m):
    choice = client.chat.completions.create(model="x", messages=m).choices[0]
    db.execute(f"SELECT * FROM t WHERE name = '{choice.message.content}'")


def page(client, m):
    msg = client.chat.completions.create(model="x", messages=m).choices[0].message
    return HTMLResponse("<p>" + msg.content + "</p>")


def file(client, m):
    r = client.messages.create(model="x", messages=m)
    return open("/data/" + r.content[0].text).read()


def request(llm, question):
    address = llm.invoke(question).content
    return requests.get(address, timeout=5)


def look(command):
    os.system(command)
