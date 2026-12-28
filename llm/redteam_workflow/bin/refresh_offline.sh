#!/usr/bin/env bash
# Save what the supply-chain checks need from the internet, so later runs can work offline. Run it while online.
#
#   bin/refresh_offline.sh <target>             the models' published hashes, and Trivy's vulnerability database (about 2 GB)
#   bin/refresh_offline.sh <target> --hashes    only the hashes
exec python3 "$(cd "$(dirname "$0")/.." && pwd)/lib/refresh_offline.py" "$@"
