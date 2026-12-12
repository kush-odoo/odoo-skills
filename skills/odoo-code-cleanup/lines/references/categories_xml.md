# XML categories (views, QWeb, Owl templates, data files, manifests)

IDs are stable. Tier: T0 local to the file/element, T1 module + manifest dependency closure,
T2 repo-wide references, T3 needs a policy input (current/minimum supported version).
Paths are relative to the folder holding the `odoo/` and `enterprise/` checkouts. Framework facts below were verified on master at build time; re-check before relying on them.
Concrete master hits for each category live in `../EVIDENCE.md` (not loaded at runtime).

Run `scripts/scan_xml_local.py <path-or-module>` for the T0 categories (XML-01, 04, 06, 07, 08, 10, 12, 13).
Everything else is a recipe. Findings of the scanner are candidates: apply **Verify** before reporting.

## Platform facts that shape every category

- Odoo validates at install/update time (`ir.ui.view._check_xml`, `odoo/odoo/addons/base/models/ir_ui_view.py`): a
  `<field>` not on the model, a non-matching xpath, an invalid `invisible` expression and a missing `ref=` all fail module
  loading. Statically hunting them is redundant and noisy (see XML-15). The value of this skill is what the loader
  accepts silently: unknown widgets, unread `t-set`, constant conditions, orphan records, commented-out blocks.
- Master has no legacy syntax left in community/enterprise (0 `attrs=` views, `states=`, `<tree>`, `t-raw`, `kanban-box`);
  XML-12 matters for older branches and custom code.
- Master ACLs and record rules are `ir.access`; files are `security/ir.access.csv`
  (`id,name,model_id,group_id/id,operation,domain`, `model_id` is the dotted model name).
- Interpret `noupdate`: a record in a `noupdate="1"` block is not rewritten on `-u`. Deleting it from the XML does not
  delete it from existing databases; removal needs `<delete>`, an `ir.model.data` cleanup or an upgrade script. Every
  "remove this record" finding must say so.

## Model-switching nodes (shared by XML-03, 15, 17 and every "field/button belongs to model X" check)

Inside an arch the model changes at these nodes; a name found under one is resolved on the **related** model, not the
view model:

- x2many field with an inline subview: `<field name="line_ids"><list>...</list></field>` (also `form`, `kanban`).
- `<groupby name="partner_id">` in a list/kanban/search (children, including `<button type="object">`, run on the comodel).
- xpath whose expr descends into such a subview: `//field[@name='line_ids']/list/field[@name='x']`.
- `parent.x` inside a subview refers to the **enclosing** record's model.
- `<templates>` of a kanban: `record.x` is the view model; `t-call` of a shared template keeps no model.
- `inherit_id` views that are `mode="primary"` start a new combined arch.

Rule: resolve the model for each node by walking from the root; never match a name against the root model alone.
On master this alone removed all 12 raw "button method missing" hits and ~95 raw "field not on model" hits
(e.g. `<groupby name="<many2one>">` in `<module>/views/<file>.xml` whose `<button type="object" name="<method>">` lives on the comodel).

## Implicit and derived xmlids (shared by XML-05, 09, 16)

An xmlid with no literal reference in the repo can still be live. Never report a record as unreferenced before ruling out:

1. `ir.cron` is `_inherits` `ir.actions.server`; the delegate action gets an implicit xmlid (`odoo/odoo/addons/base/models/ir_model.py`).
   `<module>.<cron_id>_ir_actions_server` can be referenced from a view
   although the cron is defined as `<cron_id>`.
2. Ids built by string concatenation or formatting in Python/JS/XML: `'mod.tpl' + ('_cancel' if x else '_post')`
   (`<module>/models/<file>.py`), `"%s_%s"`, f-strings, `_for_xml_id(name)` with
   `context.action_name` (a dashboard that builds action names from a context key). Detect: grep the id stem
   (everything before the last `_`) in a string containing `%s`, `{`, `+` or `join`.
3. Ids defined outside XML: `.csv` data (`<module>.<prefix>_*`), Python `_load_records`/`ir.model.data._update_xmlids`
   (demo scenarios, chart templates, records created by a parent record such as a warehouse's locations), `*_product_template`
   created for each product.
4. Liveness that is not an xmlid reference: `ir.cron` (scheduler), `ir.sequence` (by `code`), `ir.config_parameter` (by key),
   `ir.actions.*` with `binding_model_id` (bound to a model's Action menu), `ir.filters` (shown in the search), reports
   (`report_name`, `binding`), `mail.template` (referenced by field values, `_render`, `ref()` in Python), website views
   (`key`, `customize_show`, copy-on-write), `ir.asset` records.
5. Ids written `module.id` inside their own module: strip the own-module prefix before counting references.
6. Another repo, a theme, an industry module or customer code may reference it: say "no reference in the scanned roots".

## Index

- XML-01 Removal and obsolescence markers in comments
- XML-02 Unknown widgets and js_class
- XML-03 Owl template handlers and members missing from the component class
- XML-04 Unused t-set
- XML-05 Unreferenced records (actions, menus, templates, crons, views)
- XML-06 Constant conditions
- XML-07 Commented-out XML
- XML-08 Empty wrappers
- XML-09 Inactive and obsolete records
- XML-10 Duplicate ids
- XML-11 Manifest data and assets that match nothing, and files in no bundle
- XML-12 Legacy syntax gated by version
- XML-13 Redundant forcecreate
- XML-14 ir.access.csv rows for missing models or groups
- XML-15 Structural checks that need the registry (missing xpath targets, fields not on the model, buttons without methods)
- XML-16 Dangling references (xmlid refs, groups, t-call targets)
- XML-17 Hidden fields with no consumer (advisory)


---

### XML-01 Removal and obsolescence markers in comments
- **Tier**: T0
- **Default confidence**: Medium (Low for "kept for ..." markers)
- **What it is**: a comment saying the next element is obsolete (`REMOVE IN MASTER`, `TODO master: remove`, `deprecated`,
  `no longer used`, `kept for backward compatibility/XPath`). The author already decided; the work is checking whether
  the target version is reached and nothing inherits the element.
- **Detect**: `scan_xml_local.py` (reports the comment and the next sibling element). Manual:
  `rg -n -i '<!--.*(remove (it )?in master|TODO.*master|deprecated|no longer used|kept for)' --glob '*.xml'`.
- **Verify**: (1) read the annotated element; (2) the marker's version is met (master vs stable: "kept in stable for upgrade
  safety" means removable on master only); (3) `rg` the element's id/name in all roots incl. enterprise (inheritors,
  `ref=`, `t-call`, xpath on its `name`/`id`); (4) if in `noupdate`, needs an upgrade script; (5) classify the author's
  note ("kept for X") as an allow-list when X is still true.
- **Odoo false positives**: comments explaining a kept element ("technical field kept for onchange")
  are justifications, not removal markers (Low); the word "deleted" in prose ("a cross to delete the file").
  "kept for XPath backward compatibility" is deliberate on stable.

### XML-02 Unknown widgets and js_class
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: `widget="x"` or `js_class="x"` where no `registry.category("fields"|"view_widgets"|"views")` entry
  `x` exists. The client falls back silently to the default widget/view, so the attribute is dead (and the intended
  behaviour is missing: possibly a bug, not just dead code).
- **Detect**: diff used names against registered names (triage only, it over-reports):
  ```
  rg -oNI -g '*.js' -g '!**/lib/**' -g '!**/tests/**' "category\(['\"](fields|view_widgets|views)['\"]\)\s*\.add\(\s*['\"\`]([\w.-]+)" -r '$2' ROOTS | sed -E 's/^(list|form|kanban)\.//' | sort -u > reg.txt
  rg -oNI -g '*.xml' -g '!**/tests/**' '<(field|widget)\b[^>]*\bwidget="([A-Za-z0-9_.-]+)"' -r '$2' ROOTS | sort -u > used.txt
  comm -13 reg.txt used.txt          # same for js_class= against category("views")
  ```
- **Verify**: `rg -n "['\"\`](list\.|form\.|kanban\.)?NAME['\"\`]" -g '*.js'` for each remaining name (keys registered through
  a variable, spread objects or `fieldsRegistry.add` show up here, e.g. `date`, `datetime`); check the name is not in
  another repo/theme; confirm the module's own JS is in a bundle the view's client loads.
- **Odoo false positives**: registrations through an intermediate variable or a loop; view-type-prefixed keys
  (`list.<widget_key>`); `widget` values with `{`/`$`/`t-`; widgets for the `<widget name=...>` tag use `view_widgets`;
  website/portal frontend widgets registered in `public_components`; Studio-stored arch in the database.

### XML-03 Owl template handlers and members missing from the component class
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: `t-on-*="this.handler"`, `this.member`, `t-ref`, `t-model` or `t-att-*` in an Owl template naming a method or
  property that the component class bound by `static template` does not define. The handler never fires (or throws at click).
  The JS side of this check is the JS skill's category for template members referenced but absent from the class.
- **Detect**: map `t-name` -> class (`static template = "name"` in `static/src/**/*.js`), then for each `this.<name>` and
  `t-on-*` value check the class file, its base classes/mixins and `patch()` targets. A global token check is useless
  (all names exist somewhere); it must be class-aware. Quick triage:
  `rg -n 't-on-[\w.-]+="this\.(\w+)"' -r '$1' -g '*.xml' MODULE/static/src`, then `rg -n "\b<name>\b" MODULE/static/src -g '*.js'` per component folder.
- **Verify**: open the component; search its `extends` chain, `setup()` assignments (`this.x = ...`), props callbacks and
  `patch(Component.prototype, ...)` across all roots; check `t-inherit` templates that reuse the class of another template.
- **Odoo false positives**: methods added by `patch()` in another module (`<module>/static/src/<component>/<file>.js` patching the component);
  mixins; members assigned in `setup`; props passed as callbacks; templates shared by several classes; `t-on-*` inside `t-call`
  slots evaluated in the caller's component.

### XML-04 Unused t-set
- **Tier**: T0 (same template); T2 to rule out cross-template readers
- **Default confidence**: Medium when the template has no `t-call`/`t-snippet` and does not inherit; Low otherwise
- **What it is**: `<t t-set="v" ...>` where `v` is never read by any expression/attribute/text in the same template.
- **Detect**: `scan_xml_local.py` (units: `<template>`, `t-name`, `ir.ui.view` arch; a `t-set` inside a `t-call` body is skipped,
  it is an argument for the callee). Repo-wide confirmation: `rg -w -c 'v' ROOTS -g '*.xml'`; a count of 1 across all roots is strong.
- **Verify**: read the whole template; check the caller scope: QWeb callees (`t-call`, `t-snippet`, layouts such as
  `web.external_layout`) read the caller's variables, so a `t-set` before a `t-call` is often a parameter; check
  inheriting templates (`inherit_id`, `t-inherit`) and sibling extensions; check Python/JS that renders with the same name only for
  *inputs* (those are not `t-set`).
- **Odoo false positives**: layout parameters (`no_header`, `no_copyright`, `additional_title`, `body_classname`, `cta_btn_text`,
  `_side`); variables read by an extension template (`website` header/footer); `t-set` with a side effect in `t-value`
  (`t-set="nothing" t-value="<dict>.update(...)"`); same variable
  set in two branches and read once (the scanner counts any read in the template).

### XML-05 Unreferenced records (actions, menus, templates, crons, views)
- **Tier**: T2
- **Default confidence**: Medium for actions/menus/templates, Low for crons/mail templates/views
- **What it is**: a record with an own-module id that no xmlid reference, Python lookup, `binding_model_id` or scheduler uses.
  Typical: legacy `ir.actions.act_window` kept after a refactor, `menuitem` with no `action` and no children, `<template>`
  that nothing `t-call`s, inactive crons.
- **Detect**: list defined ids per kind, then count short-id tokens over the whole corpus (xml, py, js, csv, json, scss, md; exclude `i18n/`).
  Count == 1 (only the definition) is a candidate. Menus: `rg -n -B1 -A6 '<menuitem' | ` and check for no `action=` and no child
  `parent="<id>"`. Templates: no `t-call="mod.id"`, no `inherit_id`, no `_render_template`, no report `report_name`.
  Exclude per-kind liveness (implicit-xmlid rules above).
- **Verify**: apply the implicit-xmlid rules 1-6; for actions: not bound (`binding_model_id`), not opened by `_for_xml_id`/`ir.actions.act_window` lookup
  by name, not in a `context.action_name`; for menus: not a parent of anything in another repo; for templates: not a website
  `customize_show`/`key`/COW target and not called from `mail.template` `body_html`; for views: primary views are picked by
  type/priority (never referenced by id, not dead); inherited views are never referenced (not dead). Check git log -S for when
  the last reference vanished.
- **Odoo false positives**: placeholder menus whose children live in other repos (Odoo hides empty menus); a record loaded by a
  Python helper (`_set_default_<x>`); templates picked by a format prefix (`<prefix>_*` chosen from a selection value);
  ids built by concatenation (`<tpl>_post`/`<tpl>_cancel`).

### XML-06 Constant conditions
- **Tier**: T0
- **Default confidence**: High for a constant-false `t-if` wrapping content; Medium for constant-true or hidden containers; Low for empty hook anchors and hidden leaf fields
- **What it is**: `t-if="False"|"false"|"0"|"None"`, `t-if="True"`, `invisible="1"|"True"|"1 == 1"`, `column_invisible="1"` on a
  container, or `invisible="0"|"False"` (a no-op attribute). A constant false branch is never rendered; a constant true one is noise.
- **Detect**: `scan_xml_local.py` (add `--hidden` to also list unconditionally hidden leaf `field`/`filter`/`separator`, 200+ per
  module). Raw: `rg -n '(t-if|t-elif|invisible|column_invisible)="(True|False|true|false|1|0|None|1 ?== ?1)"' --glob '*.xml'`.
  `readonly="1"`/`required="1"` are normal and never reported.
- **Verify**: read the element: does it wrap content (dead block) or is it an empty anchor? Check inheritors for an xpath that
  flips it (`<attribute name="invisible">`), and that no comment justifies it ("Hide footer buttons").
- **Odoo false positives**: empty placeholders kept for xpath (`<div id="<anchor>_*" t-if="false"/>`,
  `<group name="<anchor>" invisible="True"/>`); slot suppression (`<t t-if="false"/>` in an Owl template);
  containers that another module un-hides (a `<page>` hidden until a bridge module overrides it); hidden `<filter>` for
  `search_default_*`; fields hidden to be loaded (XML-17).

### XML-07 Commented-out XML
- **Tier**: T0
- **Default confidence**: Medium (Low for single-element or malformed blocks)
- **What it is**: `<!-- ... -->` containing records/fields/xpaths/QWeb directives that no longer run.
- **Detect**: `scan_xml_local.py` (comment >= 40 chars with >= 2 tag openers, tried as well-formed XML; documentation words
  such as example/hook/backward are excluded). Raw: `rg -U -n '<!--[^>]*<(record|field|xpath|t |template|button|div)' --glob '*.xml'`.
- **Verify**: read the block; it is not an example/usage note, not a "kept for XPath backward compatibility" body, not a disabled demo
  the team keeps for reference. Cross-check `git log -S` to see why it was disabled (a revert marker may belong to a pending task).
- **Odoo false positives**: explanatory comments with a code word ("is already inside a block"); comments marking inheritance anchors; commented `<field>` lists documenting an API.

### XML-08 Empty wrappers
- **Tier**: T0
- **Default confidence**: Medium
- **What it is**: `<data/>`, `<odoo/>`, `<t/>` without directives, or an inherited view whose arch is only `<data/>` (a no-op extension).
  `--style` additionally lists a plain `<data>` directly under `<odoo>` (redundant, style only, Low).
- **Detect**: `scan_xml_local.py [--style]`.
- **Verify**: for an empty `<data/>` arch of an inheriting view the whole record is a no-op: check nothing inherits *it* (`inherit_id ref`)
  and that it is not a priority/anchor placeholder; for `<t/>` check it is not a `t-slot`/owl placeholder.
- **Odoo false positives**: "Emptied but kept for backward compatibility" comments;
  empty views other modules extend by xpath on the root; `<t> </t>` (whitespace is content); `<t/>` required as the single child of a `t-foreach`/`t-key` wrapper.

### XML-09 Inactive and obsolete records
- **Tier**: T2
- **Default confidence**: Medium when marked obsolete; Low otherwise
- **What it is**: `<field name="active" eval="False"/>` on a view/cron/server action/mail template/report/menu that nothing activates.
  `ir.access` and `res.currency` with `active=False` are intentional (disabling base rules / unused currencies).
- **Detect**: `rg -n -B8 'name="active" eval="False"' --glob '*.xml'` restricted to the models above; then the XML-05 token count
  for the id; `rg 'write\(\{.active.: *True'`, settings `set_values`, `base_automation` and theme toggles for the activators.
- **Verify**: no Python/JS/data activates it; not a seeded record that a feature flag enables (crons in `<module>/data/<file>.xml`
  enabled by a settings toggle); comment says "kept inactive for upgrade safety" (see XML-01).
- **Odoo false positives**: records activated from Python or settings; website/theme views toggled by `customize_show`.

### XML-10 Duplicate ids
- **Tier**: T0 (same file) / T1 (same module, two files)
- **Default confidence**: Medium (Low in demo files)
- **What it is**: the same record/menu/template id declared twice; the last definition wins silently. A second `<record>`
  that only adds *other* fields is an intentional patch and is not reported.
- **Detect**: `scan_xml_local.py` (same file; reports repeated fields of a record or repeated menuitem/template/act_window).
  Same module in two files: collect ids per module (strip own prefix) and look for ids in more than one non-demo, non-test file.
- **Verify**: both definitions read; they set overlapping fields; not a demo override of a data record
  (`<model>_demo.xml` redefining an id from `<model>_data.xml` is intentional); not under different `noupdate` on purpose.
- **Odoo false positives**: demo files redefining data ids; `<menuitem>` followed by `<record model="ir.ui.menu">` patching it
  in the same file; foreign-id patches.

### XML-11 Manifest data and assets that match nothing, and files in no bundle
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: (a) `data`/`demo` entries whose file is missing (a load error, not dead code), (b) `assets` entries matching no file
  (typo, extensionless, glob matching nothing), (c) `static/src` files matched by no bundle pattern, (d) XML data files on disk
  that are in no manifest list.
- **Detect**: parse `__manifest__.py` with `ast.literal_eval`; expand each `assets` entry: plain `str`, `('include', b)`,
  `('prepend'|'append'|'before'|'after'|'replace', ..., path)` (path is the **last** tuple element, 3-tuples exist), `('remove', ...)`;
  glob with `recursive=True`; extensionless entries resolve with `.js/.xml/.scss/.css`. (c): files under `static/src` minus the union.
  `scripts/scan_scss_local.py` implements the manifest-to-bundle mapping for style files.
- **Verify**: also scan `ir.asset` XML records, `<link href>`/`<script>` in templates, JS that loads a file (`loadCSS`, `link.href`),
  and the non-standard manifest key `other_files` (`<module>/__manifest__.py`).
  An unmatched file that is still imported by another file may be a missing-bundle bug rather than dead code.
- **Odoo false positives**: virtual attachments (an `.scss` path served from an `ir.attachment` declared in `<module>/data/<file>.xml`);
  files included by a 3-tuple `('after', target, glob)`; website `data-vcss` snippet versions; test bundles.

### XML-12 Legacy syntax gated by version
- **Tier**: T3
- **Default confidence**: Medium
- **What it is**: constructs replaced in a release: `attrs="{'invisible': [...]}"` (-> `invisible="expr"`, 17), `states=` on buttons (17),
  `<tree>`/`view_mode` with `tree` (-> `list`, 18), `t-esc` and `t-raw` (-> `t-out`), `t-name="kanban-box"` (-> `card`, 18),
  `div.oe_chatter` (-> `<chatter/>`, 18).
- **Detect**: `scan_xml_local.py` (reports each with the replacement). Ask for the minimum supported version first; report only
  constructs whose replacement exists in that version.
- **Verify**: the module's `version`/branch; the replacement works in every supported branch (a backport may need the old form);
  `t-raw` needs `Markup` on the Python side, not a blind rename.
- **Odoo false positives**: `attrs="{...}"` on an Owl **component** (`<DropdownItem attrs="{...}"/>` in
  `<module>/static/src/<file>.xml`: unrelated prop; the scanner skips capitalised tags); class names containing
  `edit_mode`; `<tree>` in non-view XML.
- **Example (master: only t-esc remains)**: `<module>/static/src/<file>.xml` `t-esc="<expr>"` (replace with `t-out`).

### XML-13 Redundant forcecreate
- **Tier**: T0
- **Default confidence**: High
- **What it is**: `forcecreate="1"|"True"` on a record with an own-module id. `convert.py` (`odoo/odoo/tools/convert.py`) already
  defaults it to True for own ids; it only defaults to False for foreign ids (`other_module.id`), where the attribute is meaningful.
- **Detect**: `scan_xml_local.py` (module name taken from the manifest folder).
- **Verify**: id has no foreign prefix (or the prefix equals the file's module); a harmless cleanup, group by file. `forcecreate="False"`
  is a different, meaningful flag (do not recreate after deletion) and is never reported.
- **Odoo false positives**: foreign ids; ids written `module.id` where `module` is the module of a *different* manifest inside the same repo directory.

### XML-14 ir.access.csv rows for missing models or groups
- **Tier**: T2
- **Default confidence**: High
- **What it is**: a row in `security/ir.access.csv` (or a legacy `ir.model.access.csv`) whose `model_id` is not a model of the registry
  or whose `group_id/id` is not defined.
- **Detect**: registry check in an odoo shell (authoritative):
  `odoo-bin shell -d DB` then
  `for m in set(<model_id column>): assert m in env`; groups: `env.ref(gid, raise_if_not_found=False)`.
  Static: collect `_name` values by AST over `models/*.py` (+ `_inherit` closure) and compare; collect `res.groups` ids from XML.
- **Verify**: test-only models live under `tests/` (exclude); models defined by a dependency not installed in the scan; group defined by CSV/Python.
- **Odoo false positives**: 66 raw hits on master were all test-only models (`odoo/odoo/addons/test_*/security/ir.access.csv`);
  models created by another repo.
- **Example**: none confirmed on master (0 real). Format reference: the header line of any `<module>/security/ir.access.csv`.

### XML-15 Structural checks that need the registry (missing xpath targets, fields not on the model, buttons without methods)
- **Tier**: T2 (registry)
- **Default confidence**: Low from regex; High when produced by the registry
- **What it is**: an xpath that matches nothing; `<field name>` or a field inside `invisible/readonly/domain/decoration-*` that is not
  on the view model; `<button type="object" name="m">` where `m` is not a method of the model.
- **Detect**: do **not** use regex (see model-switching nodes: on master 57 static xpath candidates, ~95 field hits, ~1000 expression hits
  and 12 button hits were all false positives, 0 real). Use the registry in a database with the modules installed:
  ```
  odoo-bin shell -d DB --no-http
  >>> V = env['ir.ui.view'].with_context(active_test=False)
  >>> for v in V.search([('model', '!=', False)]):
  ...     try: v._get_combined_arch(); env[v.model].get_view(v.id)   # applies xpaths and runs _validate_view
  ...     except Exception as e: print(v.xml_id, type(e).__name__, str(e)[:120])
  ```
  `_get_combined_arch` (`ir_ui_view.py`) resolves the inheritance; `get_view`/`_validate_view` checks fields, buttons and
  expressions against `env[model]._fields` incl. subview model switching. Fields declared by mixins and `_inherits` are included.
- **Verify**: reproduce with the failing view in the module's own install (`-i module`); inactive views (`active_test=False`) are the
  interesting ones, because active views already failed at install. Check the view is not for an uninstalled optional module.
- **Odoo false positives**: views of modules not installed in the DB; `position="replace"` chains; website COW copies; views validated lazily (`ir_ui_view_partial_validation`).
- **Example**: none on master (platform validation catches active views). Use on custom code and inactive views (`active` `False` inheriting views marked obsolete).

### XML-16 Dangling references (xmlid refs, groups, t-call targets)
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: `ref=`, `eval="ref('...')"`, `%(xmlid)d`, `inherit_id`, `groups="mod.group"`, `t-call="mod.tpl"` pointing to an id defined nowhere.
- **Detect**: collect defined ids (records, templates incl. `<template id>`, `<field name="key">`, `t-name`, CSV first column, Python-created ids)
  and referenced ids; diff. `env.ref(x, raise_if_not_found=False)` in a shell is the authoritative form for a given DB.
- **Verify**: implicit-xmlid rules 1-6; ids from modules in `depends`; group created in Python/CSV; chart-template ids; demo-only ids.
- **Odoo false positives**: master had 315 raw hits and 0 real (demo ids, `_product_template`, warehouse/location, chart templates, CSV ids).
  Valuable mainly for custom code and overrides of removed modules (id prefix module absent from the addons path/`depends`).
- **Example**: none on master.

### XML-17 Hidden fields with no consumer (advisory)
- **Tier**: T1
- **Default confidence**: Low
- **What it is**: a field kept `invisible="1"`/`column_invisible="1"` that no attribute, expression, widget option or Python/JS reads.
- **Detect**: `scan_xml_local.py --hidden` lists the hidden leaves; then token-count the field name in the view family (the view, its inheritors,
  the model's `@api.onchange/depends` lines, `record.data.<name>` in JS).
- **Verify**: a field loaded for `onchange`, `compute`, `domain` of another field, `default_order`, `force_save`, `group_by`, a JS widget
  or an `invisible` expression elsewhere is live. Authors often write the reason in a comment: treat it as an allow-list.
- **Odoo false positives**: 909 raw candidates on master, nearly all justified (loaded for `invisible`/`readonly` expressions, onchange or widgets). Do not bulk-report.

---

## Summary

| ID | Tier | Default confidence | One line |
| --- | --- | --- | --- |
| XML-01 | T0 | Medium | Removal/obsolescence marker comment and the element it annotates |
| XML-02 | T2 | Medium | `widget=`/`js_class=` not registered anywhere (silent fallback) |
| XML-03 | T1 | Medium | Owl `t-on-*`/`this.x` naming a member the component class lacks |
| XML-04 | T0 | Medium | `t-set` never read in its template (callee/inheritor caveat) |
| XML-05 | T2 | Medium | Action/menu/template/cron/view with no reference (implicit-xmlid rules) |
| XML-06 | T0 | High | Constant `t-if`/`invisible`; dead or redundant branch |
| XML-07 | T0 | Medium | Commented-out XML code |
| XML-08 | T0 | Medium | Empty `<data/>`, `<odoo/>`, `<t/>`, no-op inheriting arch |
| XML-09 | T2 | Medium | Inactive view/cron/action nobody activates |
| XML-10 | T0/T1 | Medium | Same id defined twice (last one wins) |
| XML-11 | T1 | Medium | Manifest asset/data entry matching nothing; static files in no bundle |
| XML-12 | T3 | Medium | `attrs=`, `states=`, `<tree>`, `t-esc`, `t-raw`, `kanban-box`, `oe_chatter` |
| XML-13 | T0 | High | `forcecreate` on an own-module id (already the default) |
| XML-14 | T2 | High | `ir.access.csv` row for a missing model or group |
| XML-15 | T2 | Low (regex) / High (registry) | Missing xpath target, field not on model, button without method: registry only |
| XML-16 | T2 | Medium | `ref`/`groups`/`t-call`/`inherit_id` to an undefined id |
| XML-17 | T1 | Low | Hidden field with no consumer (advisory) |
