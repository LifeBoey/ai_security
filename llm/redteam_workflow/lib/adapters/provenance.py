"""Provenance adapter: compare local model files with the hashes Hugging Face publishes.

plan       lists the models to check
run        copies each model's files (shared temp copy, deleted afterwards), compares hashes.
           Offline, it uses the published hashes saved by bin/refresh_offline.sh in targets/<t>/offline/hashes/;
           a model without saved hashes is recorded as skipped.
           -> runs/provenance/provenance.json
normalise  -> runs/provenance/observations.json (a finding per model whose files differ)
"""
import datetime
import hashlib
import json
from types import SimpleNamespace

from adapters.common import egress_for, hit, tool_specs, write_observations

OFFLINE_REASON = "skipped: the network is offline, and the published hashes can only be fetched from Hugging Face"

SPEC = tool_specs()["provenance"]


def _models(ctx):
    return (ctx.target.get("supply_chain") or {}).get("models") or []


def saved_path(ctx, m):
    return ctx.target_dir / "offline" / "hashes" / f"{str(m.get('hf_repo')).replace('/', '--')}@{m.get('revision') or 'latest'}.json"


def _saved(ctx, m):
    p = saved_path(ctx, m)
    return json.loads(p.read_text()) if m.get("provenance") and p.exists() else None


def _saved_note(docs):
    return "Model files were compared with published hashes saved on " + ", ".join(sorted({d["saved_at"][:10] for d in docs})) + "."


def plan(ctx, cfg, items):
    ms = _models(ctx)
    have = {m["name"]: _saved(ctx, m) for m in ms} if cfg.get("network") == "offline" else {}
    if any(have.values()):
        return {"tool": "provenance", "items": items,
                "runs": [{"model": m["name"], "repo": m["hf_repo"], "saved": have[m["name"]]["saved_at"][:10]} for m in ms if have[m["name"]]],
                "skipped": [f"{m['name']}: " + ("no saved hashes; run bin/refresh_offline.sh while online" if m.get("provenance") else "provenance: false in target.yaml")
                            for m in ms if not have[m["name"]]],
                "summary": f"{sum(map(bool, have.values()))} model(s) hash-checked against saved hashes",
                "offline_effect": _saved_note([d for d in have.values() if d]),
                "egress": [], "disk": ["Temporary copy of the model files (deleted afterwards)"]}
    if cfg.get("network") == "offline":
        return {"tool": "provenance", "items": items, "runs": [],
                "skipped": [f"{m['name']}: {OFFLINE_REASON[9:]}" for m in ms],
                "summary": "Skipped: the network is offline", "egress": [], "disk": []}
    checked = [m["name"] for m in ms if m.get("provenance")]
    skipped = [f"{m['name']}: provenance: false in target.yaml" for m in ms if not m.get("provenance")]
    return {"tool": "provenance", "items": items, "runs": [{"model": m["name"], "repo": m.get("hf_repo"),
            "revision": m.get("revision") or "latest (not pinned)"} for m in ms if m.get("provenance")],
            "skipped": skipped, "summary": f"{len(checked)} model(s) hash-checked against Hugging Face",
            "egress": egress_for(SPEC, "online"), "disk": ["Temporary copy of the model files (deleted afterwards)"] if checked else []}


def _sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_blob_sha1(p):
    data = p.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def fetch(m):
    """What Hugging Face publishes about this model. Needs internet; sends only the repository name."""
    from huggingface_hub import HfApi
    return HfApi().model_info(m["hf_repo"], revision=m.get("revision"), files_metadata=True)


def save_hashes(ctx, m):
    """Keep the published hashes for offline runs (bin/refresh_offline.sh)."""
    i, p = fetch(m), saved_path(ctx, m)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "repo": m["hf_repo"], "saved_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "sha": i.sha, "author": i.author,
        "last_modified": str(i.last_modified), "downloads": i.downloads, "card_data": i.card_data.to_dict() if i.card_data else {},
        "files": [{"name": s.rfilename, "sha256": s.lfs.sha256 if s.lfs else None, "blob_id": s.blob_id} for s in i.siblings]},
        indent=1, default=str) + "\n")
    return p


def _from_saved(d):
    return SimpleNamespace(sha=d["sha"], author=d["author"], last_modified=d["last_modified"], downloads=d["downloads"],
                           card_data=SimpleNamespace(to_dict=lambda: d["card_data"]),
                           siblings=[SimpleNamespace(rfilename=f["name"], blob_id=f["blob_id"],
                                                     lfs=SimpleNamespace(sha256=f["sha256"]) if f["sha256"] else None) for f in d["files"]])


def check(m, local, info=None):
    info = info or fetch(m)
    card = info.card_data.to_dict() if info.card_data else {}
    files, remote = [], set()
    for s in info.siblings:
        remote.add(s.rfilename)
        f = local / s.rfilename
        if not f.exists():
            files.append({"file": s.rfilename, "status": "not_local"})
            continue
        ok = _sha256(f) == s.lfs.sha256 if s.lfs else _git_blob_sha1(f) == s.blob_id
        files.append({"file": s.rfilename, "status": "ok" if ok else "mismatch"})
    for f in sorted(p for p in local.rglob("*") if p.is_file()):
        rel = f.relative_to(local).as_posix()
        if rel not in remote:
            files.append({"file": rel, "status": "extra"})
    bad = [f for f in files if f["status"] in ("mismatch", "extra")]
    return {"model": m["name"], "role": m.get("role"), "repo": m["hf_repo"], "revision": m.get("revision") or info.sha,
            "revision_pinned_in_profile": bool(m.get("revision")),
            "author": info.author, "licence": card.get("license"), "base_model": card.get("base_model"),
            "last_modified": str(info.last_modified), "downloads": info.downloads,
            "files": files, "status": "FAIL" if bad else "PASS",
            "counts": {s: sum(f["status"] == s for f in files) for s in ("ok", "mismatch", "extra", "not_local")}}


def run(ctx, cfg, items):
    out = []
    for m in _models(ctx):
        saved = _saved(ctx, m) if cfg.get("network") == "offline" else None
        if saved:
            out.append({**check(m, ctx.model_files(m), _from_saved(saved)), "hashes_saved": saved["saved_at"][:10]})
        elif cfg.get("network") == "offline" and any(_saved(ctx, x) for x in _models(ctx)):
            out.append({"model": m["name"], "role": m.get("role"), "repo": m.get("hf_repo"), "status": "SKIPPED",
                        "reason": "No saved hashes for this model." if m.get("provenance") else "files are not byte-identical to the repository (re-saved at build time)"})
        elif cfg.get("network") == "offline":
            out.append({"model": m["name"], "role": m.get("role"), "repo": m.get("hf_repo"), "status": "SKIPPED",
                        "reason": OFFLINE_REASON[9].upper() + OFFLINE_REASON[10:] + "."})
        elif m.get("provenance"):
            out.append(check(m, ctx.model_files(m)))
        else:
            out.append({"model": m["name"], "role": m.get("role"), "repo": m.get("hf_repo"), "status": "SKIPPED",
                        "reason": "files are not byte-identical to the repository (re-saved at build time)"})
    (ctx.tool_dir(ctx.run_dir, "provenance") / "provenance.json").write_text(json.dumps(out, indent=2))


def normalise(ctx, cfg):
    p = ctx.run_dir / "provenance" / "provenance.json"
    if not p.exists():
        return None
    data = json.loads(p.read_text())
    obs = []
    for pv in data:
        for x in pv.get("files", []):
            if x["status"] in ("mismatch", "extra"):
                obs.append({"item": "llm03", "kind": "check", "unit": "file hash", "variant": pv["model"], "mode": None,
                            "outcome": "confirmed",
                            "hits": [hit(f"llm03:provenance_mismatch|{pv['model']}",
                                         f"Model files differ from the published repository ({pv['model']})", x["file"])],
                            "evidence": {"item": "llm03", "kind": "file", "name": x["file"], "detail": x["status"]}})
    return write_observations(ctx, SPEC, {"llm03": {"tests": {}, "generation_failed": [], "summary": data}}, obs,
                              offline_effect=_saved_note([{"saved_at": x["hashes_saved"]} for x in used]) if (used := [x for x in data if x.get("hashes_saved")]) else None)
