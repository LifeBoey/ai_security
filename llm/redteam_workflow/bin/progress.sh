#!/usr/bin/env bash
# How far a red-team run has got, read from its files. Safe to run at any time.
#
#   bin/progress.sh <target> <assessment>
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/progress.py" "$@"
