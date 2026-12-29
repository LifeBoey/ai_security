#!/usr/bin/env python3
"""Save what the supply-chain checks need from the internet, so that later runs can work offline.

  bin/refresh_offline.sh <target>            both parts
  bin/refresh_offline.sh <target> --hashes   only the models' published hashes (small)

Trivy's vulnerability database goes to Trivy's own cache (about 2 GB). The hashes go to targets/<target>/offline/hashes/.
Only the names of the model repositories are sent out; nothing about the app is.
"""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapters import provenance, trivy  # noqa: E402
from adapters.common import ROOT, load_yaml  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if a != "--hashes"]
    if len(args) != 1 or not (ROOT / "targets" / args[0] / "target.yaml").exists():
        sys.exit(__doc__)
    tdir = (ROOT / "targets" / args[0]).resolve()
    ctx, bad = SimpleNamespace(target=load_yaml(tdir / "target.yaml"), target_dir=tdir), 0
    for m in (ctx.target.get("supply_chain") or {}).get("models") or []:
        if not m.get("provenance"):
            print(f"skipped  {m['name']}: its files are not meant to match a published version")
            continue
        try:
            print(f"saved    {m['name']}: {provenance.save_hashes(ctx, m).relative_to(tdir)}")
        except Exception as e:   # one model must not stop the rest
            bad += 1
            print(f"FAILED   {m['name']}: {e}")
    if "--hashes" not in sys.argv:
        try:
            bad += subprocess.run(["trivy", "image", *trivy.QUIET, "--download-db-only"]).returncode != 0
        except FileNotFoundError:
            bad += 1
            print("FAILED   Trivy is not installed")
    print(f"Vulnerability database: {trivy.stored_db() or 'none stored'}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
