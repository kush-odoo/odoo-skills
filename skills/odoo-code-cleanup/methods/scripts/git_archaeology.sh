#!/usr/bin/env bash
# Run `git log -S <symbol>` for a short list of methods and print, per symbol,
# the newest commit that removed that identifier from a line, in any file.
#
# Intended use: the dead-code workflow invokes this ONLY for methods that
# ended as `Unused` or `Test-Only` (no production reference, no framework
# dispatch). Running it earlier — before classification — is pure waste.
#
# Usage:
#   scripts/git_archaeology.sh <repo_root> <symbol> [<symbol> ...]
#
# For each symbol it prints:
#   <symbol> <short-sha> <subject line>
# or:
#   <symbol> (no git history hit)
#
# When you need the full diff for the hit, follow up manually with:
#   git -C <repo_root> show <sha> -S "<symbol>" -p

set -euo pipefail

if [[ $# -lt 2 ]]; then
    cat >&2 <<'EOF'
usage: git_archaeology.sh <repo_root> <symbol> [<symbol> ...]
EOF
    exit 2
fi

repo="$1"; shift
if [[ ! -d "$repo/.git" && ! -f "$repo/.git" ]]; then
    echo "error: $repo does not look like a git working tree" >&2
    exit 2
fi

# `git log -S` is a linear scan — on a big repo it can take 30-60s per symbol.
# Default to the last 3 years because the question "what removed the last caller"
# is almost always answered by a recent-ish commit; override with SINCE if you
# need deeper history.
SINCE="${SINCE:-3 years ago}"

# Lines of the commit that hold the symbol, removed minus added.
net_removed() {
    git -C "$repo" show --format= -U0 "$1" -S"$2" 2>/dev/null \
        | awk -v s="$2" 'index($0, s) && !/^(---|\+\+\+) / { if (/^-/) n++; else if (/^\+/) n-- } END { print n + 0 }'
}

for sym in "$@"; do
    # -S picks commits that change the NUMBER of occurrences of <sym>; the newest one that
    # lowers it removed the last call (or moved it: read the diff).
    newest="" found=""
    while read -r sha subject; do
        newest="${newest:-$sha $subject}"
        if (( $(net_removed "$sha" "$sym") > 0 )); then
            found="$sha $subject"
            break
        fi
    done < <(git -C "$repo" log --since="$SINCE" -S"$sym" --format='%h %s' -n 15 2>/dev/null || true)
    if [[ -n "$found" ]]; then
        printf '%s %s\n' "$sym" "$found"
    elif [[ -n "$newest" ]]; then
        printf '%s %s (added or moved it; no removal found)\n' "$sym" "$newest"
    else
        printf '%s (no git history hit within SINCE=%s)\n' "$sym" "$SINCE"
    fi
done
