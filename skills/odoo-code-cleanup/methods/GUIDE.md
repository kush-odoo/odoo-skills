# Odoo Dead Code Detector

Find Python and JavaScript methods inside an Odoo module that no longer have
any live reference, and classify each one with enough context that a developer
can decide — safely — whether to remove it.

The single hardest false positive in this task: a method name shared across
several Odoo models or JS components. `<method>` on `<model_a>` is not
the same method as `<method>` on `<model_b>`, and a `self.env["<model_a>"].<method>()` call references only the first. This skill's design
is built around that fact: every method is anchored to its class / Odoo model
/ JS component, and every candidate reference is resolved back to the receiver
before it counts as a hit.

## Workflow

Five stages. Stop at any stage where the user is already satisfied.

1. **Shortlist**: run `methods/scripts/count_references.py`. It runs the inventory
   (`methods/scripts/build_inventory.py`) on the module, or on the module and all its
   dependents with `--with-dependents`, counts references split into
   production and test code, and prints only what needs attention:

   - `no_reference`: no production reference anywhere. A non-empty `tests`
     list means **Test-Only**.
   - `outside_only`: the only production hits are outside the audited modules
     and the method is not an override. Usually a same-named method on an
     unrelated model.
   - `likely_overridden`: names only; overrides whose callers live in a base
     class outside the audited modules.
   - `routes`: routes that declare their own URL.
   - `registry`: registry entries.

   Two structural lists come from ast-grep (`odoo-review-plus/ast-grep/README.md`):
   `odoo-js-patch` lists every `patch(target, {...})` for the patch-member
   check, and `odoo-override-without-super` lists ORM overrides that drop
   `super()` (a replacement that may leave base code dead, or a bug to
   report instead of cleaning).

   Definitions and `super` calls are not counted as references. An override
   chain in which every link only calls `super` is dead, and counting those
   calls would hide it.

2. **Resolve**: work through the shortlist using
   `methods/references/reference_resolution.md`. On a long shortlist, send
   the raw hit listing per method (file:line of each name hit across the
   addon roots) to a fast read-only background subagent; the class-by-class verdict stays in the main session.

   - `no_reference`: confirm there is no dynamic dispatch
     (`methods/references/framework_hooks.md`).
   - `outside_only`: resolve each outside hit to its class or model. If none
     targets this method's model, it is unused.
   - `likely_overridden`: check the base class only for names that look
     wrong, for example a method that calls `super` when the base class no
     longer defines it.
   - `routes`: search templates, JS, Python and mail templates for a link to
     each URL. A route nothing links to is reported, with the caveat that
     external links and bookmarks cannot be ruled out.
   - `registry`: check each key has a consumer (`widget=`, `js_class=`,
     `tag=`, `useService`).

   Methods the script does not print have a name-level production reference
   inside the audited modules. Treat that as evidence, not proof: if the user
   asks about one specific method, resolve its references by class anyway.

3. **Classify**: put every method in one of six buckets — **Used**,
   **Framework Invoked**, **Overridden / Inherited**, **Test-Only**,
   **Potentially Unused**, **Unused** — per
   `methods/references/classification_and_output.md`. Never force an uncertain case
   into **Unused**.

4. **Git archaeology (no production reference only)**: for the methods that
   end as **Unused** or **Test-Only**, run
   `methods/scripts/git_archaeology.sh <repo-root> <symbol> ...` and read the commit
   to learn what added the method and what removed its last production
   caller. Do not run git history on methods resolved as Used / Framework
   Invoked / Overridden: the hash adds nothing to a settled verdict and each
   `git log -S` call is a 30-60s scan.

5. **Way out for Test-Only**: for each Test-Only method, recommend one
   resolution: remove the method with its tests, point the tests at the live
   method that replaced it, move it into test code, or ask the author when
   the production caller looks accidentally removed. The decision table is in
   `methods/references/classification_and_output.md`.

Then emit the report using the format in
`methods/references/classification_and_output.md`.

## Running the scripts

```bash
# One module, references searched across all addon roots and the ORM core.
python3 methods/scripts/count_references.py <path/to/module> \
    --roots <enterprise> <odoo/addons> <odoo/odoo> > /tmp/refs.json

# The module and every module that depends on it, directly or transitively.
python3 methods/scripts/count_references.py <path/to/module> --with-dependents \
    --roots <enterprise> <odoo/addons> <odoo/odoo> > /tmp/refs.json
```

Always include the ORM core directory in `--roots`; base-model hooks are
called from there. Write the output to a scratch file and read the tiers you
need. Use `methods/scripts/build_inventory.py <module> --pretty` directly only when
you need a class's full method list, `_inherit` chain or field callbacks.

Both scripts skip `__pycache__`, `i18n`, `static/lib`, `static/description`
and `doc`. The inventory skips `tests/` and `static/tests/`; the counter
reads them separately to find test call sites.

## When to load each reference file

- `methods/references/framework_hooks.md` — when deciding whether a candidate with no
  references is secretly framework-dispatched. Covers decorators, ORM / view
  hooks on `models.Model`, mixin hooks, dynamic dispatch, and OWL / view-layer
  lifecycle methods.
- `methods/references/reference_resolution.md` — when scanning for references and
  deciding whether a grep hit actually points at the method you're checking.
  Covers Python call-site patterns, XML button → model routing, QWeb report
  model context, JS `orm.call`, `this.method()`, `patch()` dispatch, and
  registry consumption.
- `methods/references/classification_and_output.md` — when assigning a bucket and
  writing the final report. Holds the six-category taxonomy, the Test-Only
  way-out table, the public-RPC caveat, the `patch()` member matrix, and the
  exact output format.

## Scope

In scope: Python methods (model, wizard, controller, report, module-level)
and JavaScript methods (class methods, getters, `patch()` members, registry
entries, routes) inside one Odoo module, or inside a module and all the
modules that depend on it.

Out of scope: XML view / action / menu / QWeb dead code and SCSS dead code, and
obsolete lines or branches inside live methods (the lines mode (`lines/GUIDE.md`)).

## Ignore and traversal rules

The scripts already skip the generated and vendored paths listed above. When you
`rg` by hand in stages 2-4, skip them too, because hits there are translations,
vendored libraries or docs and never real callers:

```bash
--glob '!**/__pycache__/**' --glob '!**/*.pyc' --glob '!**/i18n/**'
--glob '!**/static/lib/**' --glob '!**/static/description/**' --glob '!**/doc/**'
```

Scan `tests/` and `static/tests/` separately from production code, in the
module and in every dependent addon, so that Test-Only methods surface and
every test that would break on removal is listed.

## Accuracy principles

- Never flag a method as unused just because a text search fails to find a
  reference. Resolve each candidate reference first; absence of a hit matters
  only once you've shown the code can't reach the method through dispatch
  conventions (ORM hooks, mixin hooks, registry consumption, dynamic dispatch).
- Never mark a method as used only because its name appears somewhere. A hit
  on `<method>` under `self.env["<model_b>"].<method>()`
  is not a reference to `<ModelA>.<method>`.
- Prefer precise classification over aggressive reporting. When a reference
  cannot be resolved confidently (unresolvable dynamic dispatch, missing base
  class), classify as **Potentially Unused**, not **Unused**.
- Use the inventory's `framework_hook` tag as a first filter, not as proof.
  The script's catalog is good, not exhaustive; a method the script didn't
  tag can still be framework-invoked (e.g., `_default_name` written as a bare
  callable instead of a string). Consult `framework_hooks.md` before flagging.
