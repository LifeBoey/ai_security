#!/usr/bin/env bash
# Run one assessment of one target. Thin wrapper around lib/workflow.py.
#
#   bin/run_all.sh <target> <assessment> plan                 # write plans/PLAN.md; run nothing
#   bin/run_all.sh <target> <assessment> run                  # plan, confirm, run every tool, build the report
#   bin/run_all.sh <target> <assessment> report               # rebuild the report from existing results
#
# Options (this invocation only): --items llm01 llm06 · --tools promptfoo trivy · --online | --offline
#                                 --with-optional · --yes (skip the confirmation prompt)
#
# <target>      folder under targets/ with a target.yaml (facts about the app)
# <assessment>  folder under targets/<target>/assessments/ with an assessment.yaml (scope and method)
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/workflow.py" "$@"
