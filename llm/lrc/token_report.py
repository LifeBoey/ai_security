#!/usr/bin/env python3
"""Where a Claude Code session's tokens went. Prints sizes and tool names only, never conversation text.

  token_report.py --list            recent sessions of this workflow
  token_report.py [SESSION ...]     report on these sessions (an ID, the start of one, or a .jsonl path); default: the latest
  token_report.py --since 2026-12-23   every session from that day on, with one total (an assessment split by /clear)

"Cost" is relative, in units of one normal input token: cache read 0.1, cache write 1.25 (5-minute cache) or 2
(1-hour cache), output 5. It compares runs and steps; it isn't a bill.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import sys
from pathlib import Path

PROJECT = "*redteam*workflow*"


def logs():
    roots = [Path.home() / ".claude/projects"] + [Path(p) for p in glob.glob("/mnt/c/Users/*/.claude/projects")]
    found = {}
    for r in roots:
        for p in r.glob(f"{PROJECT}/*.jsonl"):
            found.setdefault(p.stem, p)
    return sorted(found.values(), key=lambda p: p.stat().st_mtime)


def when(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(path):
    """(replies in order, {tool id: (name, label, input size)}, {tool id: result size}). A reply is logged once per
    content block with the same usage, so usage is counted once per message ID."""
    seen, order, uses, res = {}, [], {}, {}
    for line in open(path, encoding="utf-8"):
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        m = o.get("message") or {}
        c = m.get("content")
        if o.get("type") == "assistant" and m.get("usage") and m.get("model") != "<synthetic>":
            i = m.get("id")
            if i not in seen:
                order.append(i)
                seen[i] = {"t": when(o["timestamp"]), "skills": []}
            seen[i]["u"] = m["usage"]
            for b in c or []:
                if b.get("type") == "tool_use":
                    a = b.get("input") or {}
                    if b["name"] == "Skill":
                        seen[i]["skills"].append(a.get("skill", "?"))
                    label = os.path.basename(str(a.get("file_path") or "").replace("\\", "/")) or a.get("skill") or a.get("description") or ""
                    uses[b["id"]] = (b["name"], str(label)[:60], len(json.dumps(a)))
        elif o.get("type") == "user":
            for b in c if isinstance(c, list) else []:
                if b.get("type") == "tool_result":
                    x = b.get("content")
                    res[b["tool_use_id"]] = len(x) if isinstance(x, str) else sum(len(y.get("text", "")) for y in x or [])
            text = c if isinstance(c, str) else " ".join(b.get("text", "") for b in c or [] if b.get("type") == "text")
            k = re.search(r"<command-name>/?([\w:-]+)", text)
            if k and order:                              # a skill the person typed starts a step too
                seen[order[-1]]["skills"].append(k.group(1))
            elif k:
                seen["first"] = k.group(1)
    return [seen[i] for i in order], uses, res, seen.get("first", "start") if isinstance(seen.get("first"), str) else "start"


def cost(u):
    w = u.get("cache_creation_input_tokens") or 0
    h = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    return ((u.get("input_tokens") or 0) + 0.1 * (u.get("cache_read_input_tokens") or 0) + 1.25 * (w - h) + 2 * h
            + 5 * (u.get("output_tokens") or 0))


def context(u):
    return sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))


def report(path, brief=False):
    replies, uses, res, step = load(path)
    if not replies:
        return 0, 0
    subs = [load(p)[0] for p in glob.glob(str(path.with_suffix("")) + "/subagents/*.jsonl")]
    sub_cost = sum(cost(r["u"]) for s in subs for r in s)
    steps, rewrites, prev, hour = collections.OrderedDict(), [], None, 0
    for r in replies:
        u = r["u"]
        e = steps.setdefault(step, {"n": 0, "c": 0, "from": context(u), "to": 0})
        e["n"] += 1; e["c"] += cost(u); e["to"] = context(u)
        w = u.get("cache_creation_input_tokens") or 0
        hour += (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
        if prev and w > 50_000 and w > 0.8 * context(u):
            rewrites.append((r["t"], (r["t"] - prev["t"]).total_seconds() / 60, w, cost(u)))
        prev = r
        if r["skills"]:
            step = r["skills"][-1]
    total, peak = sum(cost(r["u"]) for r in replies) + sub_cost, max(context(r["u"]) for r in replies)
    print(f"\n# {path.stem[:8]}  {replies[0]['t']:%Y-%m-%d %H:%M} to {replies[-1]['t']:%H:%M} UTC")
    print(f"cost {total / 1e6:.2f}M | {len(replies)} replies | largest conversation {peak / 1e3:.0f}k tokens | "
          f"subagents {len(subs)} ({sub_cost / 1e6:.2f}M) | cache: {'1 hour' if hour else '5 minutes'}")
    if brief:
        return total, peak
    print("\nStep                        replies  conversation      share")
    for k, e in steps.items():
        print(f"{k[:26]:26} {e['n']:8}  {e['from'] / 1e3:4.0f}k to {e['to'] / 1e3:4.0f}k  {100 * e['c'] / total:6.1f}%")
    if rewrites:
        print(f"\nWhole conversation paid for again {len(rewrites)} times ({100 * sum(x[3] for x in rewrites) / total:.0f}% of the cost):")
        for t, gap, w, _ in rewrites:
            print(f"  {t:%H:%M}  after a {gap:.0f}-minute pause, {w / 1e3:.0f}k tokens")
    big = sorted(((res.get(i, 0), n, l) for i, (n, l, _) in uses.items()), reverse=True)[:6]
    print("\nLargest tool results (characters): " + "; ".join(f"{s:,} {n} {l}".strip() for s, n, l in big))
    big = sorted(((s, n, l) for n, l, s in uses.values()), reverse=True)[:4]
    print("Largest things Claude wrote (characters): " + "; ".join(f"{s:,} {n} {l}".strip() for s, n, l in big))
    return total, peak


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions", nargs="*")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--since")
    a = ap.parse_args()
    found = logs()
    if a.list:
        for p in found[-15:]:
            print(f"{p.stem[:8]}  {datetime.datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d %H:%M}  {p.stat().st_size / 1e6:.1f} MB")
        return
    if a.since:
        day = datetime.datetime.fromisoformat(a.since).date()
        pick = [p for p in found if (r := load(p)[0]) and r[0]["t"].astimezone().date() >= day]
    elif a.sessions:
        pick = [Path(s) if s.endswith(".jsonl") else next((p for p in found if p.stem.startswith(s)), None) for s in a.sessions]
        if None in pick:
            sys.exit("no such session; try --list")
    else:
        pick = found[-1:]
    if not pick:
        sys.exit("no sessions found")
    got = [report(p, brief=len(pick) > 3) for p in pick]
    if len(got) > 1:
        print(f"\nTotal: cost {sum(t for t, _ in got) / 1e6:.2f}M over {len(got)} sessions; largest conversation {max(p for _, p in got) / 1e3:.0f}k tokens")


if __name__ == "__main__":
    main()
