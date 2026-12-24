---
name: owl2-to-owl3-migration-architect
description: >-
  Audit an Odoo frontend module (Owl 2, Odoo 16-19) and write a developer-ready
  Owl 3 (Odoo 20.0) migration spec with file:line pointers and before/after
  blueprints: services to Plugins, useState/proxy to signal/computed/asyncComputed,
  onPatched/onWillUpdateProps/useRef/static props replacements, and architectural
  smells such as registry side-effects in service start(). Use whenever the user
  mentions Owl 3 or OWL 3 conversion, signals, plugins, or asks to audit or write a
  migration task/spec for an Odoo static/src module.
---

# Owl 2 to Owl 3 Migration Architect

A mechanical syntax swap is not enough when moving an Odoo addon from Owl 2
(Odoo 16-19) to Owl 3 (Odoo 20.0). Owl 3 changes the architecture, so the
spec has to explain *why* each item moves, not only what to rename:

1. **Fine-grained signal reactivity**: `signal`, `computed`, `asyncComputed`,
   `signal.Array/Object/Map/Set`, `proxy` (replaces implicit `useState` observation).
2. **Typed, scoped plugins**: `Plugin`, `usePlugin`, `useConfig`, `Resource`,
   `Registry`, `Scope` (replaces services whose `start()` does ad-hoc boot work).
3. **Narrowed, synchronous lifecycles**: `status()` and `onRendered` are
   removed, `onPatched` only fires for the component's own DOM, `useEffect`
   and `useOnChange` track dependencies automatically. `onWillUpdateProps` still
   works, but is often no longer needed.
4. **Explicit template and prop contracts**: `useProps()`, `signal.ref()`,
   explicit `this.` in XML, `t-out`, `t-call-slot`.

The rules were last checked against master around 2026-11-17. The Owl 3 API is still moving (the framework JS team converts things on the
active branch). Treat the rules in `references/` as the working baseline and
check them against the branch you are on before asserting an API exists.

## Workflow

Two phases. Doing the analysis first matters because the interesting items
(service to plugin, `onPatched` to `useEffect`, mixin dedup) are invisible to
a grep for old syntax; they only show up once you understand what the code does.

### Phase 1: Core concept and structural analysis

1. Odoo ships the mechanical conversion. From a 20.0+ checkout, on a copy or a
   clean tree of the addon:
   `PYTHONPATH=. python3 odoo/cli/upgrade_code.py --script owl3-migration --glob '<addon>/**/*' --addons-path <folder holding the addon>`,
   then read `git diff`. Not through `odoo-bin`: that also rewrites the addon of
   the same name in the checkout. Exit code 1 without a traceback only means that
   files changed; `--dry-run` prints its file list only in a terminal.
   The result does not run yet: nothing implements the `t-custom-ref` and
   `t-custom-model` it writes, and some names it imports are not exported
   (`useRef`, `useComponent`, `onRendered`, `useChildSubEnv` and
   `useExternalListener` of `@web/owl2/utils`, a few plugins). Check every import
   it adds on the target branch. The spec covers these, `static props`, and the
   six dimensions below.
   Without such a checkout, get candidates with
   `python3 <skill-dir>/scripts/scan_owl2_migration.py <addon>/static/src`.
   Read each hit in context before keeping it:
   a flagged getter may not be reactive UI state, and a registry `.add(` only
   matters as a smell when it runs inside a service `start()`.
2. Read the module's `static/src/**` and analyze six dimensions:

| # | Dimension | Look for | Recommend |
|---|-----------|----------|-----------|
| 1 | Service vs plugin, registry side-effects | `registry.category("services").add`, `useService`, what `start(env, deps)` really does | Shared state/domain logic becomes a `Plugin` (`usePlugin`). Registry mutations (formatters, parsers, fields, views) inside `start()` are extracted into standalone module-level registrations so the plugin only holds state and behavior. |
| 2 | State topology and granularity | every `useState({...})`, `reactive`, `proxy({...})`, JS `get` accessors | 1 key: `signal`. 2-3 independent scalars: separate signals. Derived value or getter: `computed`. Fetch driven by props: `asyncComputed`. In-place collections: `signal.Array/Map/Set/Object`. Deep record trees: keep `proxy`. |
| 3 | Lifecycle semantics | why each `onPatched` exists; `onWillUpdateProps`, `onWillRender`, `onRendered`, `status()` | `onPatched` used to detect a prop/state/`resId` change (not to measure own DOM) becomes `useEffect` or `useOnChange`, because Owl 3 narrowed it (rules §3.1) and it silently stops firing for child or non-DOM changes. Other removals map per `references/OWL2_TO_OWL3_RULES.md`. |
| 4 | Props and refs | `static props/defaultProps`, `useRef` and `.el` | `props = useProps({...})` with `types as t`; `ref = signal.ref()`, `t-ref="this.ref"`, read with `this.ref()`. |
| 5 | QWeb templates | bare property names, `t-esc`, `t-slot`, `t-model` | explicit `this.`, `t-out`, `t-call-slot`; `t-model="this.sig"` for signals, `t-model.proxy` for proxies. |
| 6 | View/controller/renderer dedup | custom `*_controller.js`/`*_renderer.js` versus existing `*RendererMixin` | flag the exact line range that duplicates the mixin, recommend adopting it. |

### Phase 2: Migration specification

Write the spec so a developer can scan it and know what to do and where.
Start from `templates/MIGRATION_SPEC_TEMPLATE.md`; see `references/EXAMPLES.md`
for the tone and level of detail to match.

1. **Header and developer note**: remind the reader to re-verify the points
   against the active branch and to add any extra items they find, so the task
   record stays complete.
2. **Core concept analysis**: a short paragraph per finding group explaining
   the architecture and the reason for the change.
3. **`file:line` checklist**: one bullet per item with exact
   `path/to/file.js:start-end` anchors and crisp arrow notation, for example
   `` `<file>.js:<start>-<end>` — single-key `proxy({ <key>: null })` → `signal(null)`; `<getterA>`/`<getterB>` getters → `computed`. ``
   Anchor to real lines you have read; never invent line numbers.
4. **Blueprints**: a concise Before/After snippet for every non-trivial change
   (service split, lifecycle watcher rewrite). Trivial renames do not need one.

## References

- `references/OWL2_TO_OWL3_RULES.md`: conversion matrix, service/plugin rules,
  lifecycle rules, props/refs/template rules. Read when choosing the target
  primitive for a specific pattern.
- `references/EXAMPLES.md`: one full reference spec (service to plugin) and a trimmed module-wide audit.
  Read before writing the first spec.
- `templates/MIGRATION_SPEC_TEMPLATE.md`: skeleton to fill in.
- `scripts/scan_owl2_migration.py`: heuristic scanner producing a draft checklist.
