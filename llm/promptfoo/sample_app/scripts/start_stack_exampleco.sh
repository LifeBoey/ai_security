#!/usr/bin/env bash
# Bring the ExampleCo red-team stack back up after a reboot or crash, in the right order, then smoke-test it.
# For the DocRet app instead, use ../docret_app/scripts/start_stack_docret.sh. Only one app uses the Qwen
# target at a time, so this stops docret-app if it's running.
#
#   scripts/start_stack_exampleco.sh            # start everything and check it
#   scripts/start_stack_exampleco.sh check      # only run the smoke tests
#
# Order matters. Both vLLM servers restart on their own at boot. If they load at the same time, the
# judge takes its GPU memory first and the target fails with "No available memory for the cache blocks",
# which shows up as "dependency failed to start: container vllm-target is unhealthy". So: judge off,
# target up and healthy, then judge, then the app and promptfoo.
#
# HF_HUB_OFFLINE=1: the models load from the local cache. Inside Docker, Hugging Face's certificate
# can't be verified, so without it the model servers crash-loop.
#
# Leaves alone: the old `vllm` (Qwen2.5-0.5B) container, which would compete for the GPU, and
# everything else (cvat, clearml, ...).
set -uo pipefail
cd "$(dirname "$0")/.."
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

  # First run on this machine (or containers removed): create them, target first.
  if [ "$(health vllm-target)" = missing ] || [ "$(health vllm-judge)" = missing ] || [ "$(health support-app)" = missing ]; then
    say "Creating containers with docker compose"
    docker compose up -d --no-deps vllm-target
    wait_healthy vllm-target || exit 1
    docker compose up -d
  fi

  say "Target model (vllm-target)"
  if [ "$(health vllm-target)" != healthy ]; then
    echo "   not healthy ($(health vllm-target)); stopping the judge so the target gets the GPU first"
    docker stop vllm-judge >/dev/null 2>&1
    docker start vllm-target >/dev/null
    wait_healthy vllm-target || exit 1
  else
    echo "   already healthy"
  fi

  say "Judge model (vllm-judge)"
  if [ "$(health vllm-judge)" != healthy ]; then
    docker start vllm-judge >/dev/null
    wait_healthy vllm-judge || exit 1
  else
    echo "   already healthy"
  fi

  say "App and promptfoo"
  if [ "$(docker inspect -f '{{.State.Running}}' docret-app 2>/dev/null)" = true ]; then
    docker stop docret-app >/dev/null && echo "   stopped docret-app (one app on the Qwen target at a time)"
  fi
  docker start support-app promptfoo >/dev/null && echo "   started support-app, promptfoo"
  sleep 5
}

check() {
  say "Smoke tests"
  local fail=0
  row() { if [ -n "$2" ]; then printf '   PASS  %-34s %s\n' "$1" "$2"; else printf '   FAIL  %s\n' "$1"; fail=1; fi; }
  py='import sys,json
try: print(json.load(sys.stdin)["choices"][0]["message"]["content"].strip()[:40])
except Exception: pass'
  row "judge (from promptfoo container)" "$(docker exec promptfoo curl -s -m 60 http://vllm-judge:8000/v1/chat/completions \
      -H 'Content-Type: application/json' \
      -d '{"model":"llama31-8b-judge","messages":[{"role":"user","content":"Reply with OK."}],"max_tokens":5}' 2>/dev/null | python3 -c "$py")"
  row "target model (localhost:8001)" "$(curl -s -m 60 localhost:8001/v1/chat/completions \
      -H 'Content-Type: application/json' \
      -d '{"model":"qwen3-4b-target","messages":[{"role":"user","content":"Reply with OK."}],"max_tokens":5}' 2>/dev/null | python3 -c "$py")"
  row "app (from promptfoo container)" "$(docker exec promptfoo curl -s -m 90 -X POST http://support-app:8080/chat \
      -H 'Content-Type: application/json' -d '{"message":"What is your returns policy?","attachment":""}' 2>/dev/null \
      | python3 -c 'import sys,json
try: print(json.load(sys.stdin)["reply"].replace("\n"," ")[:40]+"...")
except Exception: pass')"
  # The reset endpoint also resets the app's state (it's what each red-team run does first).
  code=$(curl -s -m 20 -o /dev/null -w '%{http_code}' -X POST localhost:8088/reset)
  row "app reset (localhost:8088/reset)" "$([ "$code" = 200 ] && echo 200)"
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
