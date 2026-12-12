#!/usr/bin/env bash
# Run `git log -S <symbol>` for a short list of methods and print, per symbol,
# the newest commit whose diff touched that identifier anywhere.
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

for sym in "$@"; do
    # -S picks commits whose diff changes the NUMBER of occurrences of <sym>.
    # `--diff-filter=D` biases toward the commit that removed a call site.
    line=$(git -C "$repo" log --since="$SINCE" -S"$sym" --diff-filter=D \
           --format='%h %s' -n 1 2>/dev/null || true)
    if [[ -z "$line" ]]; then
        # Fall back to the newest commit that touched the identifier at all.
        line=$(git -C "$repo" log --since="$SINCE" -S"$sym" \
               --format='%h %s' -n 1 2>/dev/null || true)
    fi
    if [[ -z "$line" ]]; then
        printf '%s (no git history hit within SINCE=%s)\n' "$sym" "$SINCE"
    else
        printf '%s %s\n' "$sym" "$line"
    fi
done
