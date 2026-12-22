#!/usr/bin/env bash
# Fail if any tracked text file contains an em dash. The one exception is the official licence
# name, "Open Government Licence—Halifax", which must keep its em dash. Run from the repository root.
set -euo pipefail

dash=$(printf '\342\200\224')  # the em dash in UTF-8; works in every bash version
found=$(git ls-files -z | xargs -0 grep -I -n -- "$dash" 2>/dev/null \
    | grep -v "Open Government Licence${dash}Halifax" || true)
if [[ -n "$found" ]]; then
    echo "Em dashes found (rewrite the sentence, or use a comma, colon or full stop):"
    echo "$found" | cut -c1-200
    exit 1
fi
echo "No em dashes outside the licence name."
