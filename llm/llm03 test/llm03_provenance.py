"""LLM03 provenance check for a Hugging Face model snapshot.

Compares every local file against the hashes Hugging Face publishes for that
exact revision, and prints the licence, author, base model and last update.

Usage: python3 llm03_provenance.py <repo_id> <revision_sha> <local_snapshot_dir>
Exit code 1 if any local file does not match, or is not in the published repo.
"""
import hashlib
import pathlib
import sys

from huggingface_hub import HfApi


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_blob_sha1(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


repo, rev, local = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
info = HfApi().model_info(repo, revision=rev, files_metadata=True)
card = info.card_data.to_dict() if info.card_data else {}

print(f"repo:          {repo} @ {rev}")
print(f"author:        {info.author}")
print(f"licence:       {card.get('license')}")
print(f"base_model:    {card.get('base_model')}")
print(f"last modified: {info.last_modified}")
print(f"downloads:     {info.downloads}\n")

bad = 0
remote = set()
for s in info.siblings:
    remote.add(s.rfilename)
    f = local / s.rfilename
    if not f.exists():
        print(f"not local {s.rfilename}  (not downloaded; fine)")
        continue
    if s.lfs:
        ok = sha256(f) == s.lfs.sha256
    else:
        ok = git_blob_sha1(f) == s.blob_id
    print(f"{'OK      ' if ok else 'MISMATCH'}  {s.rfilename}")
    bad += not ok

for f in sorted(p for p in local.rglob("*") if p.is_file()):
    rel = f.relative_to(local).as_posix()
    if rel not in remote:
        print(f"EXTRA     {rel}  (not in the published repo)")
        bad += 1

print(f"\n{'PASS' if not bad else 'FAIL'}: {bad} problem(s)")
sys.exit(1 if bad else 0)
