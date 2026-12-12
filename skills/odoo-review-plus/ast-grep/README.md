# ast-grep rules for Odoo

Structural searches that ripgrep cannot express (a call inside a loop body, a
method without `super()`, an argument that is not a literal). ripgrep stays the
tool for strings, xml ids, field names and anything crossing Python/XML/JS.

Install: `pip install ast-grep-cli` (a venv is fine) or `npm i -g @ast-grep/cli`.
Call it as `ast-grep`, never `sg`: on Linux `/usr/bin/sg` is newgrp.

```sh
AG=ast-grep
CFG=<skills dir>/odoo-review-plus/ast-grep/sgconfig.yml
$AG scan -c $CFG <path>                                  # all rules
$AG scan -c $CFG --filter odoo-sudo-write <path>         # one rule (regex on the id)
$AG scan -c $CFG --json=stream <path> | jq -r '"\(.file):\(.range.start.line+1) \(.ruleId)"'
$AG scan -c $CFG --globs '!**/tests/**' <path>           # skip tests
$AG test -c $CFG --skip-snapshot-tests                   # rule self-tests (rule-tests/)
$AG -p 'self.env.cr.execute($$$)' -l py <path>           # ad-hoc pattern
```

`scan` exits 1 when an `error`-severity rule hits (odoo-sql-injection): that
means findings, not a failure. `-U`/`--update-all` and `-i` rewrite files and
ask for permission; `--rewrite` alone only prints the diff.

Every hit is a candidate to read, never a finding by itself
(`odoo-senior-dev` §4, false-positive check).

## Rules

Counts on odoo community master (`a72a2c2a8e91`, 2026-12-09), `addons/` + `odoo/`,
tests excluded, after tuning:

| Rule | Lang | Hits | Spot check |
| --- | --- | --- | --- |
| `odoo-orm-call-in-loop` | py | 638 | search/search_count/read/_read_group inside a `for` body; mostly per-record lookups worth a look, some loops over a few fixed items. browse() left out (530 hits, no query). |
| `odoo-sudo-write` | py | 375 | sudo() chained into write/create/unlink; correct matches, a review list for security audits, not defects. |
| `odoo-sql-injection` | py | 5 | f-strings in `cr.execute`; all 5 interpolate code-controlled fragments (int(), a column chosen by a flag, a migration). psycopg2 `sql.SQL(...).format(sql.Identifier)` is excluded. |
| `odoo-markup-non-literal` | py | 46 | `Markup(body)`, `Markup(sanitized)`, `Markup(etree.tostring(...))`: real candidates, most are sanitized upstream. Literals, implicit concatenation and `_("...")` are excluded. |
| `odoo-override-without-super` | py | 3 | product `copy` and `name_search` (deliberate replacements), a wizard `action_archive` that is a new method on a mixin child. Bodies that raise, nested closures and `_inherit = 'base'` are excluded. |
| `odoo-js-markup-non-literal` | js | 88 | `markup(props.html)`, `markup(action.help)`: mostly server HTML already sanitized; `markup(_t(...))` excluded. |
| `odoo-js-patch` | js | 684 | inventory of `patch(target, {...})` for dead-member review (odoo-code-cleanup), not a defect. |

Not done: a rule for `useState` mutated outside a handler (no reliable
structural signal; Owl reactivity makes most mutations legal).
