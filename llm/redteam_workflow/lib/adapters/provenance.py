"""Provenance adapter: compare local model files with the hashes Hugging Face publishes.

plan       lists the models to check
run        copies each model's files (shared temp copy, deleted afterwards), compares hashes.
           Offline, nothing can be fetched from Hugging Face, so every model is recorded as skipped.
           -> runs/provenance/provenance.json
normalise  -> runs/provenance/observations.json (a finding per model whose files differ)
"""
import hashlib
import json

from adapters.common import egress_for, hit, tool_specs, write_observations

OFFLINE_REASON = "skipped: the network is offline, and the published hashes can only be fetched from Hugging Face"

SPEC = tool_specs()["provenance"]


def _models(ctx):
    return (ctx.target.get("supply_chain") or {}).get("models") or []


def plan(ctx, cfg, items):
    ms = _models(ctx)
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


def check(m, local):
    from huggingface_hub import HfApi
    info = HfApi().model_info(m["hf_repo"], revision=m.get("revision"), files_metadata=True)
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
        if cfg.get("network") == "offline":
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
    return write_observations(ctx, SPEC, {"llm03": {"tests": {}, "generation_failed": [], "summary": data}}, obs)
