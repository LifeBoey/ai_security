#!/usr/bin/env bash
# Review the LLM judge's calls for one assessment in a browser. Thin wrapper around lib/review.py.
#
#   bin/review.sh <target> <assessment>                        serve the review page on http://localhost:8765/
#   bin/review.sh <target> <assessment> --list                 print the entries (full text) as JSON
#   bin/review.sh <target> <assessment> --list --group         the same, near-identical attacks grouped (template printed once)
#   bin/review.sh <target> <assessment> --agent-drafts F.yaml  store drafted verdicts for the page to show
#
# Options: --port 8765 · --host 127.0.0.1 · --sample-passes 5 (judge passes to spot-check)
# The page's Submit button rebuilds the report and keeps the server running (verdicts can still change);
# stop the server once the verdicts are final.
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/review.py" "$@"
