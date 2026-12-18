# Odoo Obsolete Code Finder

Find code that is obsolete **inside** constructs that are still alive: a line
in a useful method, a branch of a condition, a prop of a component, an
attribute of a view node, a declaration in a CSS rule. A method can be
perfectly used and still contain a guard that can never be false, a variable
nobody reads, a `super()` call to a method that no longer exists, or a
workaround for a version nobody supports.

Whole unused methods are the job of the methods mode (`methods/GUIDE.md`). Run it first
when the user wants a full cleanup; this skill takes over below the method.

## What "obsolete" means here

A piece of code is obsolete when removing it, or simplifying it to a fixed
outcome, cannot change behaviour for any supported use. Seven families:

| Family | Question |
| --- | --- |
| **Unreachable / constant** | Can this line or branch ever run? Is the condition fixed given the code, the manifest or the target version? |
| **Write-only / unused** | Is the value, argument, kwarg, key, prop, ref, import, constant or attribute ever read? |
| **Redundant** | Does it repeat what the framework or the surrounding code already does (pass-through `super`, `sudo().sudo()`, duplicate declaration, identical branches)? |
| **Dangling reference** | Does it point at something that no longer exists (patch of a missing `super` method, template member missing from the class, depends entry of a removed field)? |
| **Version-obsolete** | Is it a compat shim, deprecated-API leftover or version gate for versions below the minimum supported? |
| **Marked for removal** | Does a comment say so (`remove in master`, `TODO master`, `deprecated`, `legacy`)? |
| **Dead text** | Commented-out code, empty wrappers and rules, stale suppressions. |

The per-language catalogs of concrete categories (IDs `PY-`, `JS-`, `XML-`,
`CSS-`) are in `lines/references/categories_*.md`.

## Workflow

1. **Scope.** Settle the target: a module, a directory, a file, a method, or
   the diff of a branch. Settle the policy inputs once: the **current
   version** (read it from the repo, never assume it) and the **minimum
   supported version** (ask if the user has not said; without it, version
   gates and compat shims are reported as Low confidence, never as dead).

2. **Tier-0 scan (local, cheap).** Run the scanners for the file types in
   scope. They report only what can be decided from the file itself.

   ```bash
   python3 lines/scripts/scan_python_local.py <path>            # PY- local categories
   bash    lines/scripts/run_js_local.sh <path>                 # JS- local categories (ESLint)
   python3 lines/scripts/scan_owl_templates.py <path>           # template <-> component
   python3 lines/scripts/scan_xml_local.py <path>               # XML- local categories
   python3 lines/scripts/scan_scss_local.py <path>              # CSS- local categories
   ```

   `scan_scss_local.py --roots <addons dirs...>` adds the repo-wide pass
   (classes with no emitter, unused variables and mixins). Pass **every**
   addons directory (community, enterprise, custom); a partial list
   over-reports. `scan_python_local.py` takes `--jsonl`; `scan_xml_local.py`
   takes `--roots`, `--hidden`, `--style`. Categories without a scanner are
   recipes in the reference: run them by hand.

   Every scanner skips `__pycache__`, `i18n`, `static/lib`,
   `static/description`, `doc` and, by default, `tests/`. Write output to a
   scratch file; read it by category.

3. **Higher tiers (only for categories the user wants, or whose candidates
   need them).** Load the category entry; its **Tier** says what the check
   needs:

   - **T1**: the module's manifest dependency closure (is the guarded
     module a hard dependency? does the base model define the method?).
   - **T2**: repo-wide references (`rg -w` over py, js, xml, csv and
     `static/tests`; `scan_scss_local.py --roots ...` for CSS).
   - **T3**: policy input (current and minimum supported version).

4. **Verify every candidate** with the **Verify** steps of its category and
   the cross-cutting rules in `lines/references/false_positives.md`. A scanner hit
   is a candidate, not a finding. Read the surrounding method, and for
   overrides read the parent chain.

5. **Classify and report** per `lines/references/classification_and_output.md`:
   a confidence (High / Medium / Low), the proposed change, and what must be
   removed together with it.

6. **Git evidence (optional, T2/T3 findings only).** For a finding that
   survives, `git log -S'<symbol>' -- <file>` names the commit that dropped
   the last reader or added the shim. Use it to support the report ("last
   reader removed in `<sha>`"), not to decide it. Skip it for local findings.

## Choosing the files to read

Load only what the task needs. The categories files are 6-8k tokens each:
for a scanner hit or one category, grep its id (`rg -n "^### PY-07" <file>`)
and read that section's line range, not the whole file. Read a whole file
only for a full audit of that file type, and only once per session.

- `lines/references/categories_python.md`: when scanning `.py` files.
- `lines/references/categories_js.md`: when scanning `static/src` JS or Owl templates.
- `lines/references/categories_xml.md`: when scanning views, QWeb, data, security,
  manifests.
- `lines/references/categories_scss.md`: when scanning `.scss` / `.css`.
- `lines/references/false_positives.md`: **always**, before reporting any finding.
- `lines/references/classification_and_output.md`: when assigning confidence and
  writing the report.
- `lines/EVIDENCE.md`: build-time hits and scanner precision. Not needed for an
  audit; read it only when changing a scanner or a category.

## Accuracy principles

- **Report evidence, not suspicion.** Each finding states what was checked,
  not just what looks odd. A candidate you could not verify is Low
  confidence and says why.
- **Master is not the world.** Code that is dead on master may be live on an
  older supported branch, and a guard that is redundant for the module may be
  needed when the module runs without its soft dependency. Always say which
  branch and which dependency set the verdict assumes.
- **Behaviour first.** Removing a line must not change behaviour. When a
  line has a side effect you cannot rule out (a property access that raises,
  a `sudo()` that changes the env, a `.ensure_one()` that guards an invariant,
  a `super()` call in a mixin chain), it is not redundant.
- **Do not duplicate linters.** Where CI already enforces a rule (unused
  imports, unreachable code and `debugger` in JS), expect few hits and report
  what the scanner finds without extra analysis.
- **Public means reachable.** A public method or route stays reachable over
  RPC or HTTP; its arguments and kwargs are part of that interface. Unused
  parameters of public methods are Low confidence.
- **Never apply changes unasked.** This skill reports. Edit files only when
  the user asks for the cleanup, and then list what is removed together
  (a field, its view usages, its depends entries, its tests).

## Scope

In scope: Python, JS, Owl/QWeb templates, XML data and views, manifests,
security CSV, SCSS and CSS inside Odoo addons (community, enterprise and
custom).

Out of scope: whole unused methods and classes (the methods mode (`methods/GUIDE.md`)),
bug verification (`odoo-bug-analysis`), style and convention review
(`odoo-review`), security audit (`odoo-security`), and Owl 2 to Owl 3
migration planning (`owl2-to-owl3-migration-architect`).
