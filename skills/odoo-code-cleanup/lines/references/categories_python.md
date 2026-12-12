# Python obsolete-code categories (PY-NN)

Line, branch, condition and attribute level obsolescence inside methods that are otherwise alive. Whole unused
methods belong to the methods mode (`methods/GUIDE.md`). IDs are stable; do not renumber.

Tiers: **T0** local to the method/file. **T1** module plus manifest `depends` closure. **T2** repo-wide references
(odoo, enterprise, upgrade, upgrade-util, and a note that downstream/custom code is unseen). **T3** needs a policy input
(current version, oldest supported source version).

Scanner: `scripts/scan_python_local.py <path-or-module> [--min-confidence low|medium|high] [--categories PY-08,...] [--jsonl] [--include-tests]`
covers the T0 categories PY-01, 02, 06, 07, 08, 09, 10, 14, 15, 19, 20, 21, 22, 23. Everything else is a recipe below.
Every scanner hit is a candidate: run the category's Verify steps before reporting.

PY-22 is not obsolete code by itself: hints only. `SyntaxWarning`s from old migration scripts are suppressed;
files with syntax errors are skipped and listed on stderr.

Master is already clean for these old APIs (0 hits in odoo/addons, odoo/odoo, enterprise outside tests): `name_get`,
`_name_search`, `group_operator`, `digits_compute`, `select=True`, `@api.multi`/`@api.one`, `fields_view_get`, `odoo.osv`,
`odoo.exceptions.Warning`, `states=` on fields, `_logger.warn`. They matter only when auditing an older branch or custom code.

## Index

- PY-01 Version-gated branch that cannot vary
- PY-02 Removal marker / compatibility shim comment
- PY-03 Hard-dependency guard: `'model' in self.env`
- PY-04 Guarded lookup of a record/module the module itself guarantees
- PY-05 Optional-feature probe on an attribute the class owns
- PY-06 Constant condition / constant boolean expression
- PY-07 Unreachable statement
- PY-08 Write-only local or accumulator
- PY-09 Dead store (overwritten before any read)
- PY-10 Unused loop variable
- PY-11 Dead argument or kwarg on a private helper
- PY-12 Context key set but never read
- PY-13 Unused module-level constant
- PY-14 Commented-out code
- PY-15 Unused import
- PY-16 Unused field / compute without consumers
- PY-17 Obsolete field parameter or attribute
- PY-18 Dead `@api.depends` entry
- PY-19 Pass-through super override
- PY-20 Redundant sudo / ensure_one / mapped / filtered / with_context
- PY-21 No-op statement
- PY-22 Dead or swallowing try/except
- PY-23 Identical branches
- PY-24 Deprecated-API leftover (shim still called)
- PY-25 Override whose parent no longer exists
- PY-26 Migration / init leftover


---

### PY-01 Version-gated branch that cannot vary
- **Tier**: T0 for upgrade scripts located under a versioned folder; T3 for `0.0.0` scripts and "oldest supported version" gates
- **Default confidence**: High
- **What it is**: `util.version_gte("saas~<V>")` inside `migrations/saas~<W>.1.3/*.py` with `<V>` <= `<W>`. `version_gte(V)` tests the *target* series (upgrade-util `misc.py`), a script only runs when target >= its own folder version, so `version_gte(V)` with V <= folder version is always True and `not version_gte(V)` is dead. Core code has no `release.version_info` branches; the gate lives in upgrade scripts.
- **Detect**: `scan_python_local.py <upgrade-or-module>/migrations --categories PY-01` (parses `<mod>/migrations/<ver>/` and `upgrade/migrations/<mod>/<ver>/`; folders `X.Y.a.b` or `saas~X.Y.a.b`; only `version_gte`, also inside `not`, `and/or`, ternaries). Manual: `rg -n "version_(gte|between)\(" migrations`.
- **Verify**: read `upgrade-util/src/util/misc.py` `version_gte` semantics; confirm the folder version; confirm the gate is not in a `0.0.0` or `end-*` script spanning several targets; for `version_between(a, b)` compare both bounds by hand. Removing a branch also removes now-unused imports/locals (re-run PY-08/PY-15 after).
- **Odoo false positives**: `V > folder version` (script spans several targets) is meaningful; code under `upgrade-util/src/util/*` targets OLD source versions and is not dead; `0.0.0` scripts need the oldest supported source version (T3); scripts under `migrations/*/tests`.

### PY-02 Removal marker / compatibility shim comment
- **Tier**: T3 (compare the stated version with the current master version, read from `odoo/odoo/release.py`) then T2 (callers of the shim)
- **Default confidence**: Medium (marker has version/"master"/"stable"), Low otherwise
- **What it is**: author-flagged temporary code: `TODO remove in master`, `remove when v<version> is deprecated`, `retro-compat`, `kept for backward compatibility`. Written on a stable branch, forward-ported to master and forgotten. ~140 hits in odoo/addons + enterprise; ~60 are real removal markers.
- **Detect**: `scan_python_local.py <path> --categories PY-02`; manual `rg -in "#.*(todo.*remove|remove (me )?(in|when|after)|retro-?compat|backward.?compat|clean me|kept for)"`.
- **Verify**: parse the version in the comment against the current version; read the guarded code and find its consumers (templates/JS params/tokens named in the comment, `git log -S`); decide whether stored data (old emails, tokens, mailings, DB values) can still be in the legacy shape. Report as "overdue" only with a version proof.
- **Odoo false positives**: shims serving clients outside the repos (IoT boxes on older versions, mobile apps, links in sent emails, saved records); "in master" written on a stable branch that is now master is a candidate, not proof; the regex matches prose ("needs to be removed from the package") - the scanner already drops most.

### PY-03 Hard-dependency guard: `'model' in self.env`
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: `if '<model>' in self.env:` where `<model>` is defined by a module in the transitive `depends` closure of the current module: always true, the else path and any `x = None` initialiser become dead.
- **Detect**: build manifest closure (`__manifest__.py` `depends`, recursive), map `_name = 'x'` to defining modules, AST `Compare(Constant in <expr>.env)`; flag when a defining module is in closure(m) + {m}. rg seed: `rg -n "['\"][a-z_.]+['\"] (not )?in (self\.)?env\b"`.
- **Verify**: the defining module is a hard dependency of the module that contains the check (not auto_install, not a bridge); the check is not in a mixin/abstract model consumed by modules with fewer dependencies; confirm `_name`, not only `_inherit`.
- **Odoo false positives**: mixins and base models probe on purpose (a shared mixin checking for a model of an unrelated app is a legitimate optional-feature probe); registry partially loaded during install.

### PY-04 Guarded lookup of a record/module the module itself guarantees
- **Tier**: T1
- **Default confidence**: Low
- **What it is**: `env.ref('own_module.xmlid', raise_if_not_found=False)`, `try: env.ref(...) except ValueError`, or `module_installed('x')` on an own-module or hard-dependency xmlid, followed by code that handles "not found" although it cannot happen, or that dereferences the result unguarded anyway.
- **Detect**: AST `Call(.ref)` with `raise_if_not_found=False` or surrounded by `except ValueError` whose first-arg module is in the closure (889 candidates in the corpus, most are not dead); `module_installed('x')` where x is in the closure (0 true hits).
- **Verify**: the record is non-deletable and non-demo (`noupdate`, no `ir.model.data` removal in upgrade scripts), or the same xmlid is dereferenced unguarded elsewhere; the result is not tested afterwards (`if not x`). Otherwise keep.
- **Odoo false positives**: users can delete non-protected records; `noupdate` data and demo data; `base.main_company`; views toggled by users (an intentional `raise_if_not_found=False` on such a view is not dead); records removed by upgrade scripts.

### PY-05 Optional-feature probe on an attribute the class owns
- **Tier**: T1
- **Default confidence**: Low
- **What it is**: `hasattr(self, 'f')`, `getattr(self, 'm', default)`, `'f' in self._fields` inside a concrete model that itself defines `f` (or whose hard dependency does). Always true.
- **Detect**: per-model field/method map from `fields.X(...)` and `def` in classes with `_name`/`_inherit`; AST `hasattr/getattr(self, Constant)` and `Compare(Constant in self._fields)`; flag only inside a concrete (non-abstract, non-mixin) class that defines the attribute.
- **Verify**: class is not a mixin/abstract/`_inherit` extension shared by modules with fewer dependencies; attribute is not added by a soft-dependency module.
- **Odoo false positives**: 47 `hasattr/getattr(self, const)` hits are nearly all mixin probes (`<module>/models/<mixin>.py`: `hasattr(self, '<field>')` on a model the mixin does not own): legitimate. 0 true hits for `in self._fields`.
- **Example**: none confirmed in master. Keep as a hint; do not report without a concrete model that defines the attribute.

### PY-06 Constant condition / constant boolean expression
- **Tier**: T0
- **Default confidence**: High (constant `if`/`elif`/assert-tuple), Medium (`or True`, `is` literal)
- **What it is**: `elif False:`, `if 0:`, `x or True`, `assert (cond, "msg")`, `if (a, b):`. One branch never runs, or the expression result is constant. `while True` is idiomatic and ignored.
- **Detect**: `scan_python_local.py <path> --categories PY-06`; AST `If/While/IfExp` with `Constant` test, `BoolOp(Or, ..., True)`, `BoolOp(And, ..., False)`, non-empty tuple test.
- **Verify**: read the branch (a `# TODO` placeholder branch such as `elif False:  # TODO <who>` is a decision for the owner); for `x or True` look at the callers of the returned value. A constant tied to a feature flag kept as `if False:` to disable code is a deliberate switch: report as "commented-out in disguise", not as a bug.
- **Odoo false positives**: `rules_seen.add(...) or True` is the set-add-in-comprehension idiom, skipped by the scanner; `if DEBUG:` flags are not constants for the scanner.

### PY-07 Unreachable statement
- **Tier**: T0
- **Default confidence**: High
- **What it is**: statements after `return/raise/continue/break`, or after an `if/else` whose branches all end that way. Rare in Odoo (lint-covered): 2 hits in the corpus.
- **Detect**: `scan_python_local.py <path> --categories PY-07`.
- **Verify**: confirm no `finally`/hoisting subtlety; an `else:` that returns followed by `return error` is the usual shape.
- **Odoo false positives**: trailing docstring/`pass` after a `return` (the scanner skips them).

### PY-08 Write-only local or accumulator
- **Tier**: T0
- **Default confidence**: High (pure right-hand side or fresh container), Medium (right-hand side has calls)
- **What it is**: a local assigned but never read, or initialised and only accumulated into (`x = self.env['m']` then `x |= rec`, `x = []` then `x.append()`, `d[k] = v`). The whole variable and the lines feeding it can go.
- **Detect**: `scan_python_local.py <path> --categories PY-08`. Logic: per function, stores of plain `x = ...`/`x |= ...` versus loads; mutating-method receivers and subscript stores count as non-reads only for variables initialised from a list/dict/set literal or constructor; recordset variables (`.update()`, `.write()` are effects) never get that treatment. Skipped: functions using `locals()/vars()/eval/exec/global/nonlocal`, tuple unpacking, `_x` names, `# noqa` on the line or the line above.
- **Verify**: grep the name in the whole function including closures; a right-hand side with calls (`env.ref`, `search`, a business action method) may have side effects or raise on purpose: keep the call, drop the assignment; names formatted through `% locals()` or `safe_eval` contexts; the variable may be returned via a debugger-only path.
- **Odoo false positives**: alias of a shared object (`ops = res['details']; ops.append(...)` mutates `res`; the scanner skips non-fresh initialisers); `x |= rec` followed by `x.update(...)`/`x.write(...)` is a read.

### PY-09 Dead store (overwritten before any read)
- **Tier**: T0
- **Default confidence**: Medium
- **What it is**: `x = <pure>` immediately followed (same block, comments aside) by `x = <expr not reading x>`. The first assignment, usually a defensive initialiser, is dead.
- **Detect**: `scan_python_local.py <path> --categories PY-09` (consecutive statements only; anything else needs dataflow and is not attempted).
- **Verify**: nothing between the two statements reads `x` (comments only); the first value is not a deliberate default for a `try` whose failure path was removed.
- **Odoo false positives**: initialiser kept for readability; not a bug, only noise.

### PY-10 Unused loop variable
- **Tier**: T0
- **Default confidence**: Medium (Low for `range(N)` repeat loops)
- **What it is**: `for rec in records:` where `rec` is never used in the body (nor after the loop, nor via `rec |= ...`). Either a bug (the call should use `rec`) or a repeat-N loop.
- **Detect**: `scan_python_local.py <path> --categories PY-10`.
- **Verify**: read the body: the loop may be a missing-`rec` bug (`for rec in records: <obj>._<method>(...)` calls the same method N times); `for rec in self: self.field = x` is the "write once per record" smell, not obsolete code.
- **Odoo false positives**: retry/watchdog loops (`for i in range(50)`), loops that only force evaluation; tuple targets are not analysed.

### PY-11 Dead argument or kwarg on a private helper
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: parameter of a private `_helper(self, x, check=False)` never read in the body, and (usually) never passed by callers. Raw unused-arg hits are ~1900; ~450 remain after restricting to private methods whose name is defined once repo-wide, no `**kwargs`, not compute/search/inverse/onchange/constrains/default.
- **Detect**: AST: FunctionDef arg with no `Load` in the body; then `rg -n "\b_name\("` across odoo/enterprise/upgrade and inspect every call for the argument (positional or keyword).
- **Verify**: no override, patch or extension point in the repos defines the same method (parent signature to honour); no `getattr(self, f'_{x}')` dispatch; not called from XML/JS by name; not a route/report `_get_report_values`; no `# pylint: disable=unused-argument`. Removing the parameter means editing every caller in the same change.
- **Odoo false positives**: hooks designed for override (`_prepare_*`, `_get_*_values`), signatures fixed by `super()`, 1941 raw hits are mostly these. Public methods are RPC surface: do not report as dead.

### PY-12 Context key set but never read
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: `with_context(some_flag=True)` whose key is read by nothing in the repos (`context.get('some_flag')`, `context['...']`, XML `context=`, JS). The flag is a leftover from removed behaviour.
- **Detect**: collect `with_context(key=...)` kwargs and `{'key': ...}` context dicts; whole-word search across py/xml/js/csv of all repos; count 1 means the set is the only occurrence. Exclude framework keys (`lang`, `tz`, `active_test`, `mail_*`, `tracking_disable`, `default_*`, `search_default_*`, `force_company`, ...). ~4 min naive; build one token Counter over the corpus.
- **Verify**: `rg -w key odoo enterprise upgrade upgrade-util`; key built dynamically (`context.get(f'..{x}')`); forwarded to JS through an action context; consumed by downstream/custom modules (state "needs confirmation" in the report).
- **Odoo false positives**: keys designed as extension hooks for other modules; keys read through `self.env.context` aliases in mixins (grep the key string, not the accessor).

### PY-13 Unused module-level constant
- **Tier**: T2
- **Default confidence**: High when the name occurs once in the whole workspace
- **What it is**: an `UPPER_CASE` module assignment no one references.
- **Detect**: list `UPPER_CASE = ...` at module level; count references repo-wide as bare name, `module.NAME`, `const.NAME`, `from x import NAME`. A file-local count gives 552 hits, almost all false (a `const.py` read as `const.X` from sibling files).
- **Verify**: `rg -w NAME` over the whole workspace (including tests, XML data via `ref`/`eval`); not referenced from `__init__.py`/manifest/hooks; not part of a public API re-exported to other repos.
- **Odoo false positives**: `const.py` modules (`<module>/const.py` `<NAME>`, read as `const.<NAME>` from sibling files); constants imported by enterprise from community.

### PY-14 Commented-out code
- **Tier**: T0
- **Default confidence**: High (>=3 lines with control flow), Medium (2+ lines / flow), Low (single line)
- **What it is**: a block of `#` lines that parses as Python statements (old logic left behind).
- **Detect**: `scan_python_local.py <path> --categories PY-14`: groups consecutive comment-only lines at one indent, strips `# `, `ast.parse`, requires Assign/If/For/Return/... or a dotted call; skips literal-only data, `self = ...` examples, `noqa/pylint/type:/TODO/Licence` lines and prose that parses as a bare call (`# Brunei (BN)`).
- **Verify**: read the block: sample result/input documentation (`# result = {...}`, `# request_rows = [...]`) is documentation, keep; a block explaining why code was disabled may carry a TODO the owner wants; check `git blame` for a recent date before calling it stale.
- **Odoo false positives**: example data blocks in comments (`# <name> = {...}`, the scanner now skips them), `# rows = [(id1, ...)]` samples, SQL/regex samples in comments.

### PY-15 Unused import
- **Tier**: T0 (T2 when the import may be re-exported)
- **Default confidence**: High for stdlib and `odoo.*` imports, Medium for `odoo.addons.*`/relative imports
- **What it is**: a module-level import bound name never used in the file (386 hits in the corpus: `api`, `fields`, `_`, `Markup`, `literal_eval`).
- **Detect**: `scan_python_local.py <path> --categories PY-15` (AST `Name` loads, `__all__`, quoted annotations; skips `__init__.py`, `__future__`, `# noqa`, `*`). Cross-check with `ruff --select F401` if available.
- **Verify**: for `odoo.addons.*`/relative imports grep `from odoo.addons.<module>.<path> import <name>` in the workspace (re-export); `_` unused: confirm no `_(` and no `self.env._`; names used inside `safe_eval` context strings or `getattr` dispatch; imports for side effects (rare).
- **Odoo false positives**: `__init__.py` re-exports (skipped), `_vendor`, imports kept to be monkeypatched/imported by other modules (`from odoo.addons.<module>.controllers.<file> import <Controller>` in another module's controller is Medium for this reason).

### PY-16 Unused field / compute without consumers
- **Tier**: T2
- **Default confidence**: Low
- **What it is**: a model field no code, view, JS, report or data references; or a `compute=`/`related=` field nothing reads. Often flagged by an author comment (`# unused: TODO: to remove in master`).
- **Detect**: field name token count across py/xml/js/csv (exclude i18n) equal to 1; plus author markers: `rg -n "unused.*remove|remove.*master" -g '*.py'` next to `fields.`.
- **Verify**: `rg -w name` in all repos; `fields=[...]` strings in JS/RPC, `related=` chains in other modules, config-parameter-backed settings fields, `ir.model.fields` data, mixin fields, upgrade scripts (`remove_field` presence is evidence the field is meant to go); stored fields hold user data: removal needs a migration. 88 candidates, few real.
- **Odoo false positives**: fields read dynamically (`self[fname]`, `mapped(f'{x}_id')`), Studio/custom views in databases, export/import templates.

### PY-17 Obsolete field parameter or attribute
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: field arguments or class attributes that no longer do anything or are superseded: `digits_compute`, `select=`, `group_operator` (-> `aggregator`), `states=`, `_columns`, `_defaults`; arguments equal to the default (`index=False`, `store=True` on a plain computed that is never searched/grouped, `readonly=False`); an `index=True` no domain/order uses (hint only).
- **Detect**: `rg -n "digits_compute|\bselect\s*=|group_operator|states\s*=|_columns|_defaults" -g '*.py'`; defaults-equal arguments by AST on `fields.X(...)` calls.
- **Verify**: parameter removed or renamed in the target version (ORM changelog `https://www.odoo.com/documentation/master/developer/reference/backend/orm/changelog.html`; `group_operator` -> `aggregator` 17.2); for `store`/`index` hints grep search/read_group/domain usage across repos; never remove `store=True` without a migration decision.
- **Odoo false positives**: `store=True` needed for views/`order`/reports in other modules; `index` chosen for DB performance not visible in Python.
- **Example**: master is clean for the renamed parameters (0 hits, checked). Use on older branches/custom code; nothing in master to cite for `store`/`index` hints.

### PY-18 Dead `@api.depends` entry
- **Tier**: T1
- **Default confidence**: High (field does not exist), Medium (field exists but is not read by the method)
- **What it is**: a dependency naming a removed field (a commit that removes stored fields should also remove their `@api.depends` entries), or a field the compute body no longer reads.
- **Detect**: collect all fields defined per model (own + `_inherit` chain), compare with simple names (no dotted path) in `@api.depends`/`@api.constrains`/`@api.onchange`; for existing fields scan the method body for `rec.<f>`. Quick repo-wide check: depends entry whose name is not a field defined anywhere.
- **Verify**: the field is not defined by a soft-dependency or abstract mixin; dotted paths resolve through the first segment; the method is not intentionally over-depending to force recompute.
- **Odoo false positives**: depends on fields that the compute reads via `mapped`/`related` strings, on `id`, `display_name`, `create_date`; `company_dependent`; over-declaring for cache invalidation.

### PY-19 Pass-through super override
- **Tier**: T0
- **Default confidence**: Medium (Low with docstring)
- **What it is**: a method whose body only forwards the same arguments to `super().same_name(...)`. It adds nothing; only worth reporting when it also adds no decorator, default or documentation.
- **Detect**: `scan_python_local.py <path> --categories PY-19`: body (after docstring) is a single `[return] super().name(<same params, *args, **kwargs>)`, plain `super()` or `super(Cls, self)`, decorators none or `@api.model`; skipped when any parameter has a default, the decorators matter, or `super(Cls, self.with_context(...))` is used. Raw candidates before filters: 47.
- **Verify**: no decorator is lost (`@api.depends` re-attachment, `@api.model_create_multi`, `@api.ondelete`, `@api.autovacuum`); no MRO-ordering intent (`_load_records_*`, `_register_hook`); no attribute set afterwards (`get_views._readonly = False` right after the def); the signature is not widened/narrowed for RPC.
- **Odoo false positives**: overrides kept as extension anchors with a documenting docstring; `@api.depends` re-declarations.

### PY-20 Redundant sudo / ensure_one / mapped / filtered / with_context
- **Tier**: T0
- **Default confidence**: High (`.sudo().sudo()`, second `ensure_one()`), Low (style items)
- **What it is**: `.sudo().sudo()`, empty `.with_context()`, two `self.ensure_one()` in one method, `ensure_one()` with `for rec in self`, `.mapped('a').mapped('b')` instead of `mapped('a.b')`, `filtered(lambda r: True)`.
- **Detect**: `scan_python_local.py <path> --categories PY-20`. Redundant sudo needing dataflow (sudo on an already-sudo env variable) is not implemented.
- **Verify**: `ensure_one()` is often the documented precondition of a button method: keep it. `sudo(False)`, `.with_context()` used to detach the env cache, and `mapped` chains on non-relational values are not redundant.
- **Odoo false positives**: precondition guards, public method contracts, intentional `ensure_one` before a loop over a one-record `self`.

### PY-21 No-op statement
- **Tier**: T0
- **Default confidence**: High (`x = x`), Medium (`pass` in non-empty block, bare comparison/name statement)
- **What it is**: `<Name> = <Name>` inside a function, a trailing `pass` after real statements, an expression statement whose value is discarded (`<local_vals>` alone on a line, `a == b` without assert).
- **Detect**: `scan_python_local.py <path> --categories PY-21`. Not flagged on purpose: class-body `X = X` (binds a class attribute), `rec.f = rec.f` (compute idiom), docstring-then-`pass` hooks.
- **Verify**: the statement is not required for syntax (empty `else:`/`except:` body with only `pass` stays); a bare name may be a leftover debugger anchor.
- **Odoo false positives**: `pass` after a docstring in an intentionally empty hook; `...` in abstract bodies.

### PY-22 Dead or swallowing try/except
- **Tier**: T0 for structural cases, T2 for "the callee can no longer raise"
- **Default confidence**: High (handler shadowed by an earlier superclass handler, `except E: raise` only), Medium (broad `except: pass`), Low (specific `except E: pass`)
- **What it is**: handlers that can never run (`except ValueError` after `except Exception`), a try that only re-raises, `KeyError`/`ZeroDivisionError`/`AttributeError` handlers around a statement that cannot raise them, and `except ...: pass` that silently swallows errors. The last group is not obsolete by itself: report only when the guarded call can no longer fail.
- **Detect**: `scan_python_local.py <path> --categories PY-22` (comment-bearing `pass` handlers are skipped: the comment states the intent).
- **Verify**: read the callee chain (`env.ref` raises ValueError; ORM `browse().exists()`; safe_eval can raise anything, so a broad handler around it is legitimate); check the handler is not the only protection against data from outside.
- **Odoo false positives**: defensive handlers around RPC/IAP/attachments/parsing; `except Exception` in uninstall hooks (`<module>/__init__.py`).

### PY-23 Identical branches
- **Tier**: T0
- **Default confidence**: High
- **What it is**: `if c: X else: X` (also an `elif` followed by an identical `else`), `a if c else a`. The condition is irrelevant; often left after a behaviour change.
- **Detect**: `scan_python_local.py <path> --categories PY-23` (AST dump equality of body vs orelse).
- **Verify**: a comment inside one branch may explain intent (keep the distinction for future divergence?); the condition may have side effects (calls).
- **Odoo false positives**: bodies identical on purpose with different comments (rare); still worth a question to the owner.

### PY-24 Deprecated-API leftover (shim still called)
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: calls of, or overrides around, APIs marked deprecated in master: `@deprecated("...")` methods that are now no-ops, `warnings.warn("Since 19.0/20.0/21.0, use ...")` properties. Master is already clean for `name_get`, `group_operator`, `@api.multi`, `_name_search`, `fields_view_get`, `self._cr` (verified 0 hits); what remains are the project's own deprecation shims.
- **Detect**: `rg -n "@deprecated|warnings\.warn\(.*[Ss]ince [0-9]+\.[0-9]|DeprecationWarning" odoo/odoo odoo/addons enterprise -g '*.py'`; then list callers/overrides of each deprecated symbol (`rg -n "\bname\b"`). Also `request.cr/uid/context` (deprecated, `odoo/odoo/http/requestlib.py`) and `env.is_admin()/is_system()/is_superuser()` (`@deprecated`, `odoo/odoo/orm/environments.py`); both had 0 callers in addons/enterprise when verified on master at build time; re-check before relying on it.
- **Verify**: the deprecation text and its removal policy (T3); every caller/override in all repos; downstream/custom code unseen.
- **Odoo false positives**: overrides of a deprecated method that the framework still calls; compatibility needed by stable branches that share the code through forward-ports.

### PY-25 Override whose parent no longer exists
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: a method calling `super().m()` where `m` is defined by no class in the dependency closure: the parent was renamed or removed and the override would raise `AttributeError` if reached (or is dead if never reached). Overlaps the methods mode (`methods/GUIDE.md`) ("orphaned super() overrides"): use that skill for the full method-level analysis.
- **Detect**: index every `def` name repo-wide; list methods containing `super().<same name>(...)` whose name is defined exactly once (the override itself). Result in the corpus: about 30 hits, mostly legitimate stdlib/library subclasses (`write_stream`, `parseStatement`), a handful real.
- **Verify**: `rg -w name` over py/xml/js in all repos; the parent may live in a mixin of a module outside the closure, or be added by `_inherit` of a not-yet-loaded module; `git log -S name` for the rename.
- **Odoo false positives**: methods of external-library subclasses (`xmlrpc`, `pypdf`, `ofx_parser`); `_inherit` of a model whose method is generated dynamically.

### PY-26 Migration / init leftover
- **Tier**: T1
- **Default confidence**: Low
- **What it is**: `_auto_init`/`init()`/pre-init hooks doing `column_exists`, `table_exists`, `DROP`, `UPDATE ... SET` for a column that is no longer a stored field, or already superseded by an upgrade script.
- **Detect**: 66 defs in the corpus: `rg -n "column_exists|table_exists|_auto_init|def init\(" -g '*.py'`; cross-check the targeted column against the model's stored fields.
- **Verify**: most are install-time optimisations on big tables (`<module>/models/<file>.py`: `def init(self):` / `_auto_init` creating a column or index with raw SQL): not dead. Dead only when the column is not a stored field of the model any more, or an upgrade script already handles it for every supported source version (T3).
- **Odoo false positives**: install-time fast paths, database-specific indexes.
- **Example**: no confirmed dead case in master; listed so the skill does not chase the 66 candidates.

---

## Summary table

| ID | Tier | Default confidence | One-line |
|---|---|---|---|
| PY-01 | T0/T3 | High | `version_gte(V)` in an upgrade script whose folder version >= V: always true / dead branch |
| PY-02 | T3 | Medium | `TODO remove in master` / `retro-compat` shim comment: overdue or still needed? |
| PY-03 | T1 | Medium | `'model' in self.env` where the model's module is a hard dependency |
| PY-04 | T1 | Low | `env.ref(..., raise_if_not_found=False)` / `module_installed` on own or hard-dep record |
| PY-05 | T1 | Low | `hasattr`/`_fields` probe on an attribute the concrete class defines |
| PY-06 | T0 | High | constant condition (`elif False`, `or True`, tuple test) |
| PY-07 | T0 | High | statement after return/raise/continue/break |
| PY-08 | T0 | High | local assigned/accumulated but never read |
| PY-09 | T0 | Medium | dead store overwritten before any read |
| PY-10 | T0 | Medium | loop variable never used |
| PY-11 | T2 | Medium | unused argument/kwarg on a private helper (callers pass it or not) |
| PY-12 | T2 | Medium | context key set by `with_context` and read nowhere |
| PY-13 | T2 | High | module constant with one workspace-wide occurrence |
| PY-14 | T0 | Medium | commented-out code block |
| PY-15 | T0 | High | unused import (re-export check for `odoo.addons.*`) |
| PY-16 | T2 | Low | field/compute with no reader anywhere |
| PY-17 | T1 | Medium | obsolete or default-equal field parameter (master already clean for renamed ones) |
| PY-18 | T1 | High | `@api.depends` entry naming a missing/unread field |
| PY-19 | T0 | Medium | override that only forwards to `super()` |
| PY-20 | T0 | High | `.sudo().sudo()`, double `ensure_one()`, empty `with_context()` (style items Low) |
| PY-21 | T0 | High | no-op statement (`x = x`, trailing `pass`, bare expression) |
| PY-22 | T0/T2 | Medium | shadowed/re-raise-only handler; swallowing `except: pass` (hints) |
| PY-23 | T0 | High | if/else (or ternary) arms identical |
| PY-24 | T2 | Medium | callers/overrides of project-deprecated shims (`@deprecated`, `Since N.0`) |
| PY-25 | T1 | Medium | `super().m()` where no parent defines `m` |
| PY-26 | T1 | Low | `_auto_init`/`init` SQL for columns no longer stored |
