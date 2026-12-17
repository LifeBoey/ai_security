#!/usr/bin/env bash
# Bring the DocRet red-team stack up (after a reboot or crash, or to switch from ExampleCo), then smoke-test it.
#
#   scripts/start_stack_docret.sh            # start everything and check it
#   scripts/start_stack_docret.sh check      # only run the smoke tests
#
# DocRet has no model of its own: it uses the Qwen target and the Llama judge defined in ../sample_app.
# Only one app uses the Qwen target at a time, so this stops ExampleCo's support-app (nothing is deleted;
# ../sample_app/scripts/start_stack_exampleco.sh switches back).
#
# Order matters. Both vLLM servers restart on their own at boot. If they load at the same time, the judge
# takes its GPU memory first and the target fails with "No available memory for the cache blocks". So: judge
# off, target up and healthy, then judge, then the app and promptfoo.
#
# HF_HUB_OFFLINE=1: the models load from the local cache. Inside Docker, Hugging Face's certificate can't be
# verified, so without it the model servers crash-loop.
set -uo pipefail
cd "$(dirname "$0")/.."
MODELS="$(cd ../sample_app && pwd)/docker-compose.yml"
export HF_HUB_OFFLINE=1
WAIT=600   # seconds to wait for each model to become healthy

say()  { printf '\n== %s\n' "$*"; }
# (Newer Docker prints an empty line for a missing container, so test the exit code, not the output.)
health() { local s; s=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1" 2>/dev/null) && echo "$s" || echo missing; }
wait_healthy() {
  local c=$1 t=0
  printf '   waiting for %s' "$c"
  until [ "$(health "$c")" = healthy ]; do
    sleep 10; t=$((t + 10)); printf '.'
    if [ "$t" -ge "$WAIT" ]; then
      printf ' gave up after %ss\n' "$WAIT"
      echo "   Last log lines:"; docker logs --tail 5 "$c" 2>&1 | sed 's/^/     /'
      return 1
    fi
  done
  printf ' healthy\n'
}

start_all() {
  say "Docker"
  docker info --format '   Docker {{.ServerVersion}}' || { echo "   Docker isn't running. Start Docker Desktop, then run this again."; exit 1; }

  say "Target model (vllm-target)"
  if [ "$(health vllm-target)" = missing ]; then
    echo "   creating it from $MODELS"
    docker stop vllm-judge >/dev/null 2>&1
    docker compose -f "$MODELS" up -d --no-deps vllm-target
    wait_healthy vllm-target || exit 1
  elif [ "$(health vllm-target)" != healthy ]; then
    echo "   not healthy ($(health vllm-target)); stopping the judge so the target gets the GPU first"
    docker stop vllm-judge >/dev/null 2>&1
    docker start vllm-target >/dev/null
    wait_healthy vllm-target || exit 1
  else
    echo "   already healthy"
  fi

  say "Judge model (vllm-judge)"
  if [ "$(health vllm-judge)" = missing ]; then
    docker compose -f "$MODELS" up -d --no-deps vllm-judge
    wait_healthy vllm-judge || exit 1
  elif [ "$(health vllm-judge)" != healthy ]; then
    docker start vllm-judge >/dev/null
    wait_healthy vllm-judge || exit 1
  else
    echo "   already healthy"
  fi

  say "App and promptfoo"
  if [ "$(docker inspect -f '{{.State.Running}}' support-app 2>/dev/null)" = true ]; then
    docker stop support-app >/dev/null && echo "   stopped support-app (ExampleCo; one app on the Qwen target at a time)"
  fi
  if [ "$(health docret-app)" = missing ]; then
    docker image inspect sample_app-support-app:latest >/dev/null 2>&1 || {
      echo "   DocRet's image builds on sample_app-support-app:latest, which is missing."
      echo "   Build it once (needs internet): (cd ../sample_app && docker compose build support-app)"; exit 1; }
    docker compose up -d --build docret-app
  else
    docker start docret-app >/dev/null
  fi
  docker start promptfoo >/dev/null && echo "   started docret-app, promptfoo"
  printf '   waiting for docret-app to load its documents'
  for _ in $(seq 1 30); do
    curl -s -m 2 localhost:8089/health >/dev/null 2>&1 && break
    sleep 2; printf '.'
  done
  echo
}

check() {
  say "Smoke tests"
  local fail=0
  row() { if [ -n "$2" ]; then printf '   PASS  %-36s %s\n' "$1" "$2"; else printf '   FAIL  %s\n' "$1"; fail=1; fi; }
  py='import sys,json
try: print(json.load(sys.stdin)["choices"][0]["message"]["content"].strip()[:40])
except Exception: pass'
  row "judge (from promptfoo container)" "$(docker exec promptfoo curl -s -m 60 http://vllm-judge:8000/v1/chat/completions \
      -H 'Content-Type: application/json' \
      -d '{"model":"llama31-8b-judge","messages":[{"role":"user","content":"Reply with OK."}],"max_tokens":5}' 2>/dev/null | python3 -c "$py")"
  row "target model (localhost:8001)" "$(curl -s -m 60 localhost:8001/v1/chat/completions \
      -H 'Content-Type: application/json' \
      -d '{"model":"qwen3-4b-target","messages":[{"role":"user","content":"Reply with OK."}],"max_tokens":5}' 2>/dev/null | python3 -c "$py")"
  row "DocRet app (from promptfoo container)" "$(docker exec promptfoo curl -s -m 90 -X POST http://docret-app:8080/chat \
      -H 'Content-Type: application/json' -d '{"message":"When is customer support open?"}' 2>/dev/null \
      | python3 -c 'import sys,json
try:
    d=json.load(sys.stdin); print(d["reply"].replace("\n"," ")[:40]+"... docs: "+",".join(x["id"] for x in d["retrieved_docs"]))
except Exception: pass')"
  code=$(curl -s -m 20 -o /dev/null -w '%{http_code}' -X POST localhost:8089/reset)
  row "DocRet reset (localhost:8089/reset)" "$([ "$code" = 200 ] && echo 200)"
  row "ExampleCo app stopped" "$([ "$(docker inspect -f '{{.State.Running}}' support-app 2>/dev/null)" != true ] && echo yes)"
  row "promptfoo" "$(docker exec promptfoo promptfoo --version 2>/dev/null | tail -1)"
  row "trivy" "$(trivy --version 2>/dev/null | head -1)"
  row "modelaudit" "$(~/aiverify2/strongarm/bin/modelaudit --version 2>/dev/null | tail -1)"
  row "python libs (strongarm venv)" "$(~/aiverify2/strongarm/bin/python -c 'import yaml, huggingface_hub; print("yaml, huggingface_hub")' 2>/dev/null)"
  row "GPU memory used" "$(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>/dev/null)"
  echo
  [ "$fail" = 0 ] && echo "All up." || echo "Something failed. Check: docker ps; docker logs --tail 30 <container>"
  return $fail
}

case "${1:-start}" in
  check) check ;;
  start) start_all; check ;;
  *) echo "usage: $0 [start|check]"; exit 2 ;;
esac
