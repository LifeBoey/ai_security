#!/usr/bin/env bash
# Run any workflow command from any shell, with the right Python and without quoting problems.
#
#   bin/do.sh bin/run_all.sh <target> <assessment> plan
#   bin/do.sh python3 ../lrc/lrc.py brief <folder>
#   bin/do.sh bash -c 'docker ps | grep judge'        # pipes and redirects: quote the whole line once, normally
#
# On Linux, WSL and macOS it runs the command here. In Git Bash on Windows it runs it inside WSL: the command is
# encoded, so quotes, $ and paths arrive unchanged. Either way it runs in the workflow folder, with the Python from
# environment.yaml first on PATH.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -gt 0 ] || { echo "usage: bin/do.sh <command> [arguments]"; exit 2; }

case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    # The workflow folder's Linux path is in environment.yaml's run_prefix (wsl.exe --cd <path> …), else worked out.
    dir="$(sed -n 's/^run_prefix:.*--cd \([^ "]*\).*/\1/p' "$here/environment.yaml" 2>/dev/null | head -1)"
    [ -n "$dir" ] || dir="$(printf '%s' "$here" | sed -n 's#^//wsl[^/]*/[^/]*##p')"
    [ -n "$dir" ] || { echo "Can't tell the workflow folder's path inside WSL: set run_prefix in environment.yaml (owasp-llm-preflight does it)."; exit 2; }
    line="$(printf '%q ' "$@")"
    MSYS_NO_PATHCONV=1 exec wsl.exe --cd "$dir" bash -l bin/do.sh --encoded "$(printf '%s' "$line" | base64 | tr -d '\r\n')" ;;
esac

cd "$here" || exit 2
py="$(sed -n 's/^python: *\([^ #]*\).*/\1/p' environment.yaml 2>/dev/null | tr -d "\"'" | head -1)"
[ -n "$py" ] && [ -x "$py" ] && export PATH="$(dirname "$py"):$PATH"
if [ "$1" = --encoded ]; then
  eval "$(printf '%s' "$2" | base64 -d)"
else
  "$@"
fi
