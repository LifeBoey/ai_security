#!/usr/bin/env bash
# Measure an LLM judge's accuracy by re-grading an assessment's recorded replies. Thin wrapper around lib/judge_eval.py.
#
#   bin/judge_eval.sh <target> <assessment>                     the assessment's own judge, untuned
#   bin/judge_eval.sh <target> <assessment> --variant V.yaml    another judge and/or grader tuning (repeatable)
#   bin/judge_eval.sh <target> <assessment> --labels-only       show the labelled set only
#
# Sends no attacks and doesn't need the app; needs the promptfoo container and the judge. Writes <assessment>/judge_eval/.
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/judge_eval.py" "$@"
