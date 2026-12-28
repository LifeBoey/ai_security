#!/usr/bin/env bash
# Is everything a red-team run needs up and answering? Read-only; starts and stops nothing.
#
#   bin/check_stack.sh <target> [<assessment>]     promptfoo container, judge, app (one harmless message)
#
# One line per check, with the command that fixes a failure. Exit code 1 if anything is down.
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/check_stack.py" "$@"
