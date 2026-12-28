"""Write raw results and coverage as a run goes along. Standard library only: it runs inside the tool containers."""
import datetime
import json
import os
from pathlib import Path


def _write(p, doc):
    tmp = Path(str(p) + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", errors="surrogatepass")
    os.replace(tmp, p)


def save(out, items, coverage):
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    for item, rows in items.items():
        _write(Path(out) / f"{item}_local.json", {"results": {"timestamp": ts, "results": rows}})
    _write(Path(out) / "coverage.json", coverage)
