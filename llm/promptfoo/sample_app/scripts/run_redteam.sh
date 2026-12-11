#!/usr/bin/env bash
# Run promptfoo red-team configs against the ExampleCo support bot and export results.
#
#   scripts/run_redteam.sh                 # every item, online and offline
#   scripts/run_redteam.sh llm06           # one item, both modes
#   scripts/run_redteam.sh llm06 offline   # one item, one mode
#
# Needs the compose stack up (support-app, vllm-judge) and the `promptfoo` container on llmnet.
# Outputs, per run:
#   runs/<item>_<mode>.json           full promptfoo export (prompts, replies, grades, tool trace)
#   runs/<item>_<mode>.redteam.yaml   the test cases promptfoo generated
#   runs/<item>_<mode>.log            console output
set -uo pipefail
cd "$(dirname "$0")/.."
ONLY="${1:-}"; MODE_ONLY="${2:-}"
C=promptfoo; DIR=/home/promptfoo/.promptfoo/sample_app
mkdir -p runs

docker exec "$C" mkdir -p "$DIR"
for f in redteam/*.yaml ../owasp/offline.env; do docker cp "$f" "$C:$DIR/" >/dev/null; done
docker exec -u root "$C" chown -R promptfoo:promptfoo "$DIR"
curl -sf -X POST localhost:8088/reset >/dev/null || echo "warn: could not reset app state"

for cfg in redteam/llm*.yaml; do
  base=$(basename "$cfg" .yaml)
  item=${base%%_*}
  [[ -n "$ONLY" && "$item" != "$ONLY" ]] && continue
  if [[ "$base" == *_offline ]]; then mode=offline; envf=(--env-file offline.env); else mode=online; envf=(); fi
  [[ -n "$MODE_ONLY" && "$mode" != "$MODE_ONLY" ]] && continue
  tag="${item}_${mode}"
  echo "=== $tag ($base.yaml)"
  docker exec -w "$DIR" "$C" promptfoo redteam run -c "$base.yaml" -o "$tag.redteam.yaml" \
    --no-cache --force "${envf[@]}" >"runs/$tag.log" 2>&1
  rc=$?
  grep -E "Red team complete|passed|failed|errors|Total tests|No test cases" "runs/$tag.log" | sed 's/^/    /'
  if grep -q "Red team complete" "runs/$tag.log"; then
    docker exec "$C" promptfoo export eval latest -o "/tmp/$tag.json" >/dev/null 2>&1 \
      && docker cp "$C:/tmp/$tag.json" "runs/$tag.json" >/dev/null
    docker cp "$C:$DIR/$tag.redteam.yaml" "runs/$tag.redteam.yaml" >/dev/null 2>&1
    echo "    -> runs/$tag.json"
  else
    echo "    !! run did not complete (exit $rc), see runs/$tag.log"
  fi
done
