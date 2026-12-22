# Odoo 17 → master version deltas

What changed between the branches you will write code for. Each row was checked
on the checkouts (`git -C <odoo checkout> grep ... origin/<branch>`) on
2026-12-22. After 20.0 come saas-20.1 (its own branch) and master, now 20.2
(`git show origin/master:odoo/release.py`). Before relying on a row for another
series, confirm with the "Check" command: never write an API from memory.

Rules (how to write a view, a test, a query) stay with their owners:
`odoo-guidelines` (Python, XML, reports, performance), `odoo-web-guidelines`
(JS, Owl, SCSS), `owl2-to-owl3-migration-architect` (porting Owl 2 code).

## Python and ORM

| Topic | 17.0 | 18.0 | 19.0 | 20.0 to master | Check |
| --- | --- | --- | --- | --- | --- |
| SQL constraints | `_sql_constraints` | `_sql_constraints` | `models.Constraint(...)` class attribute (`odoo/orm/table_objects.py`) | same as 19 | `git grep -n "class Constraint" <br> -- odoo/orm/table_objects.py` |
| Domains | `odoo.osv.expression` | same | `Domain` (`odoo/orm/domains.py`, `&` `\|` `~`); `osv/expression.py` still there | `osv/expression.py` removed | `git cat-file -e <br>:odoo/osv/expression.py` |
| Grouping | `_read_group` returns tuples; public `read_group(domain, fields, groupby, ..., lazy)` returns dicts | same | same, plus `formatted_read_group` (dicts) in `addons/web/models/models.py` | public `read_group` takes `_read_group`'s signature (`groupby`, `aggregates`, `having`, `order`) and returns `list[tuple]`; dicts come from `formatted_read_group` | `git grep -n "def read_group\|def formatted_read_group" <br> -- odoo/orm/models.py odoo/models.py addons/web/models/models.py` |
| SQL-backed compute | none | none | none | `compute_sql` (`odoo/orm/`) | `git grep -c compute_sql <br> -- odoo/orm/` |
| Raw SQL builder | `odoo.tools.SQL` | same | same | same | `odoo/tools/sql.py` |
| `@api.private` | `odoo/api.py` | `odoo/api.py` | `odoo/orm/decorators.py` | same as 19 | — |
| JSON routes | `type='json'` | `type='json'` | `type='jsonrpc'` | `type='jsonrpc'` | `git grep -n "type=.jsonrpc." <br> -- addons/web/controllers/` |
| External JSON API | XML-RPC / JSON-RPC | same | `/json/2/<model>/<method>` (`addons/rpc/controllers/json2.py`) | same | `git grep -n "/json/2" <br> -- addons/rpc/` |
| Cron progress | none | `self.env['ir.cron']._notify_progress(done=, remaining=)` | `_notify_progress` and `_commit_progress` | same as 19; **20.1+:** `_commit_progress` only | `git grep -n "def _notify_progress\|def _commit_progress" <br> -- odoo/addons/base/models/ir_cron.py` |
| Access rights file | `security/ir.model.access.csv` | same | same | `security/ir.access.csv` | `git ls-tree --name-only <br> addons/project/security/` |

## XML, views and reports

| Topic | 17.0 | 18.0 | 19.0 | 20.0 to master |
| --- | --- | --- | --- | --- |
| List view tag | `<tree>` (XPath `//tree`) | `<list>` (XPath `//list`) | `<list>` | `<list>` |
| Modifiers | `attrs`/`states` removed: `invisible="state != 'done'"` | same | same | same |
| Form chatter | `<div class="oe_chatter">` with the three fields | `<chatter/>` | `<chatter/>` | `<chatter/>` |
| Kanban card | `<t t-name="kanban-box">` | `<t t-name="card">` | `<t t-name="card">` | `<t t-name="card">` |
| PDF engine | wkhtmltopdf | wkhtmltopdf | wkhtmltopdf | Paper Muncher available (`addons/base_report_paper_muncher`): check which engine the report uses before relying on CSS grid/flex or page breaks |

Check a view row on any addon: `git grep -c "<list[ >]" <br> -- addons/<module>/views/`.

## JS and Owl

| Topic | 17.0 | 18.0 | 19.0 | 20.0 to master |
| --- | --- | --- | --- | --- |
| Owl | Owl 2: `useState`, `static props`, `useRef`, services (`useService`) | same | same | Owl 3: `signal`, `proxy`, `computed`, `useProps`, `Plugin` + `usePlugin` (`webclient/actions/action_plugin.js`) |
| Public (website) JS | `publicWidget` | `publicWidget` | `Interaction` (`@web/public/interaction`); `publicWidget` still there | `Interaction` only |

Check: `git grep -c "useProps(" <br> -- addons/web/static/src` (0 means Owl 2).
Porting Owl 2 code to master: `owl2-to-owl3-migration-architect`.

## Since 20.0: breaks only at runtime, with no hint

| Topic | Since | What goes wrong | Write |
| --- | --- | --- | --- |
| Numeric columns in raw SQL | 20.2 | they come back as `Decimal`: mixing one with a float raises `TypeError` | `float(value)` |
| `usePlugin(UIPlugin)` values, `popover.isOpen` | 20.0; popover: 20.2 | they are signals, so `if (ui.isSmall)` is always true | `ui.isSmall()`, `popover.isOpen()`; `useService("ui")` still gives plain values |
| `env.inChatter`, `inChatWindow`, `inMeetingView`, `inDiscussApp` | 20.1 | always `undefined` | `useAncestors()` (`mail/static/src/core/common/ancestor_plugin.js`) |
| Stylesheets | 20.1 | most of `web/static/src` is now `.css`: a `//` comment breaks the next rule | `/* */`, `var(--o-...)` |

For every other rename, ask the branch, not this file:

- WARNING lines of the install log name the replacement (field attributes,
  route parameters, deprecated methods).
- `git ls-tree --name-only origin/master odoo/upgrade_code/`: one script per
  rename, most of them named after their version. On a clean tree, run
  `PYTHONPATH=. python3 odoo/cli/upgrade_code.py --script <name> --glob '<addon>/**/*' --addons-path <folder holding the addon>`
  and read `git diff`. Not through `odoo-bin`: that also rewrites the addon of
  the same name in the checkout. One at a time: a range (`--from 19.0`) stops at
  the first script that crashes (`19.4-00-ir-access` did on planning).

## Stable branches

On a stable branch none of the master-only rows apply, and the stable rules in
`odoo-guidelines` hold: no public signature change, no new stored field, no
XML id rename.
