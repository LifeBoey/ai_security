#!/usr/bin/env bash
# Runs the LangWatch OWASP pack against local vLLM models (no OpenAI / LangWatch account).
# Usage: ./run_local.sh LLM01      or  ./run_local.sh "LLM and not LLM01"   (omit to run the whole pack)
# Full output (incl. conversations for passing tests) is saved to runs/<timestamp>_<filter>.log
set -euo pipefail
cd "$(dirname "$0")"
export OPENAI_API_KEY=dummy
export OPENAI_API_BASE=http://localhost:8002/v1      # attacker + judge: Llama-3.1-8B
export OWASP_MODEL=openai/llama31-8b-judge
export OWASP_TURNS=${OWASP_TURNS:-3}                  # 8k context: keep turns low
unset LANGWATCH_API_KEY
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1    # a broken phoenix plugin in this venv crashes pytest
mkdir -p runs
LOG="runs/$(date +%Y-%m-%d_%H%M)_$(echo "${1:-all}" | tr -c 'A-Za-z0-9' '_').log"
~/aiverify2/strongarm/bin/python -m pytest test_owasp_pack.py -v -rA -m agent_test ${1:+-k "$1"} \
  -p asyncio -p no:cacheprovider 2>&1 | tee "$LOG" || true
echo "Saved: $LOG"
