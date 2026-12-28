#!/bin/bash
# Build the garak or PyRIT image. Needs the internet; everything after this runs without it.
#   containers/build.sh garak|pyrit
# Then start it once (the workflow's skills never start containers themselves):
#   docker run -d --name owasp-garak --network llmnet --memory 3g owasp-garak:0.18.0
#   docker run -d --name owasp-pyrit --network llmnet --memory 2g owasp-pyrit:1.2.1
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); lib=$here/../lib; tool=$1
ver=$(grep -E "^$tool==" "$here/$tool/requirements.txt" | cut -d= -f3)
ctx=$(mktemp -d); trap 'rm -rf "$ctx"' EXIT
cp "$here/$tool/Dockerfile" "$here/$tool/requirements.txt" "$ctx/"
mkdir -p "$ctx/code" "$ctx/certs"
cp /usr/local/share/ca-certificates/*.crt "$ctx/certs/" 2>/dev/null || true
cp -r "$lib/drivers" "$lib/app_client.py" "$ctx/code/"
if [ "$tool" = garak ]; then
  python3 - "$lib/tools/garak.yaml" > "$ctx/code/units.txt" <<'PY'
import sys, yaml
d = yaml.safe_load(open(sys.argv[1]))
print(" ".join(u for c in [*d["covers"].values(), d["outside_owasp"]] for u in c["probes"]))
PY
fi
docker build -t "owasp-$tool:$ver" "$ctx"
