#!/usr/bin/env bash
# Tier-0 ESLint pass over an Odoo addon's JS. Usage: run_js_local.sh <addon-path> [--include-tests]
# Output: JSON array on stdout: {id,file,line,end_line,rule,snippet,confidence,note}. Diagnostics on stderr.
# Locates eslint via $ESLINT_BIN, node_modules/.bin walking up from the addon, $ODOO_SRC, ~/Workspace/odoo, then `npx --no-install`.
# Never writes into the repo (config lives next to this script).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ADDON="${1:-}"; INCLUDE_TESTS=0
[ "${2:-}" = "--include-tests" ] && INCLUDE_TESTS=1
if [ -z "$ADDON" ] || [ ! -d "$ADDON" ]; then
  echo "usage: run_js_local.sh <addon-path> [--include-tests]  (addon-path must be an existing directory)" >&2; exit 2
fi
ADDON="$(cd "$ADDON" && pwd)"
SRC="$ADDON/static/src"
[ -d "$SRC" ] || { echo "no static/src in $ADDON: nothing to lint" >&2; echo "[]"; exit 0; }

find_eslint() {
  [ -n "${ESLINT_BIN:-}" ] && [ -x "$ESLINT_BIN" ] && { echo "$ESLINT_BIN"; return; }
  local d="$ADDON"
  while [ "$d" != "/" ]; do
    [ -x "$d/node_modules/.bin/eslint" ] && { echo "$d/node_modules/.bin/eslint"; return; }
    d="$(dirname "$d")"
  done
  for r in "${ODOO_SRC:-}" "$HOME/Workspace/odoo" "$HOME/odoo" "$HOME/src/odoo" "$HOME/Workspace/enterprise"; do
    [ -n "$r" ] && [ -x "$r/node_modules/.bin/eslint" ] && { echo "$r/node_modules/.bin/eslint"; return; }
  done
  if command -v npx >/dev/null 2>&1 && npx --no-install eslint --version >/dev/null 2>&1; then echo "npx --no-install eslint"; return; fi
  return 1
}
ESLINT="$(find_eslint)" || {
  echo "ERROR: eslint not found. Run 'npm install' in the odoo repo (node_modules/.bin/eslint), or set ESLINT_BIN=/path/to/eslint or ODOO_SRC=/path/to/odoo." >&2
  exit 3
}
command -v node >/dev/null 2>&1 || { echo "ERROR: node not found in PATH" >&2; exit 3; }
command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 not found (used to normalise the JSON)" >&2; exit 3; }

TMP="$(mktemp)"; trap 'rm -f "$TMP"' EXIT
ARGS=(--no-config-lookup -c "$HERE/eslint.local.config.cjs" -f json --no-warn-ignored)
[ "$INCLUDE_TESTS" = 0 ] && ARGS+=(--ignore-pattern "**/static/tests/**" --ignore-pattern "**/tests/**")
TARGETS=("$SRC"); [ "$INCLUDE_TESTS" = 1 ] && [ -d "$ADDON/static/tests" ] && TARGETS+=("$ADDON/static/tests")
# eslint exits 1 when it reports problems: that is not a failure here
(cd "$ADDON" && $ESLINT "${ARGS[@]}" "${TARGETS[@]}" >"$TMP" 2>"$TMP.err")
RC=$?
if [ "$RC" -ge 2 ] || [ ! -s "$TMP" ]; then
  echo "ERROR: eslint failed (exit $RC):" >&2; head -20 "$TMP.err" >&2; rm -f "$TMP.err"; exit 4
fi
rm -f "$TMP.err"
python3 - "$TMP" <<'PY'
import json, re, sys
MAP = {  # rule -> (JS id, confidence)
    "no-unused-vars": ("JS-01", "low"), "no-useless-assignment": ("JS-02", "medium"), "no-unassigned-vars": ("JS-02", "medium"),
    "no-constant-binary-expression": ("JS-03", "high"), "no-constant-condition": ("JS-03", "high"),
    "no-unused-private-class-members": ("JS-22", "high"), "no-console": ("JS-19", "low"), "no-debugger": ("JS-19", "high"),
}
for r in ("no-unreachable", "no-self-assign", "no-useless-return", "no-useless-constructor", "no-useless-catch",
          "no-useless-computed-key", "no-useless-rename", "no-extra-boolean-cast", "no-dupe-else-if", "no-sparse-arrays",
          "no-unused-labels", "no-empty"):
    MAP[r] = ("JS-21", "medium")
MAP["no-unreachable"] = ("JS-21", "high"); MAP["no-self-assign"] = ("JS-21", "high")
out = []
for f in json.load(open(sys.argv[1])):
    try:
        lines = open(f["filePath"], encoding="utf-8", errors="replace").read().split("\n")
    except OSError:
        lines = []
    for m in f["messages"]:
        rule = m.get("ruleId")
        if rule not in MAP:
            if m.get("fatal"):
                out.append({"id": "PARSE", "file": f["filePath"], "line": m.get("line", 0), "end_line": m.get("line", 0), "rule": None,
                            "snippet": "", "confidence": "low", "note": "parse error: " + m["message"]})
            continue
        jid, conf = MAP[rule]
        msg = m["message"]
        if rule == "no-console":  # console.warn/error are deliberate logging; keep only debug-style leftovers
            snip = lines[m.get("line", 1) - 1] if 0 < m.get("line", 0) <= len(lines) else ""
            if not re.search(r"console\.(log|debug|trace|dir|table)\b", snip):
                continue
            conf = "medium"
        if rule == "no-unused-vars" and "assigned a value" in msg:
            jid, conf = "JS-02", "medium"
        ln = m.get("line", 0)
        out.append({"id": jid, "file": f["filePath"], "line": ln, "end_line": m.get("endLine", ln), "rule": rule,
                    "snippet": lines[ln - 1].strip()[:200] if 0 < ln <= len(lines) else "", "confidence": conf, "note": msg})
out.sort(key=lambda x: (x["file"], x["line"]))
json.dump(out, sys.stdout, indent=1); print()
PY
