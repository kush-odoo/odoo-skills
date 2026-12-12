# JavaScript / Owl 3 obsolete-code categories (JS-NN)

Line, branch, member and attribute level obsolescence inside JS components and templates that are otherwise alive.
Whole unused methods belong to the methods mode (`methods/GUIDE.md`). IDs are stable; do not renumber. Tiers as in `categories_python.md`:
**T0** local, **T1** class + its template chain + manifest closure, **T2** repo-wide, **T3** policy input.

## Owl 3 facts the checks rely on (verified on master at build time; re-check before relying on them)

- Props are declared with `props = useProps({ k: t.string().optional(default) })` (field or inside `setup`); `static props`
  and `static defaultProps` are gone (2 files mention `static props`, in comments); `static propsSchema` survives in ~6 files.
  Helpers `useProps.static("name", type)` and `propComputed("name", type)` declare a prop and return a member: a prop read
  through that member is a read.
- State is `this.state = proxy({...})` (725 files); `useState(` appears in 0 files. Refs are `x = signal.ref()` read as
  `this.x()` with `t-ref="this.x"`; `useRef` is gone.
- Templates always address the component as `this.`: `this.props.k`, `this.state.k`, `t-on-click="this.method"`,
  `t-ref="this.rootRef"`. A template reference is therefore mechanically matchable to class members. `t-call` sub-templates
  share the caller's `this`. A local `t-set` variable is read WITHOUT `this.` (reading it as `this.x` is a bug, see JS-11).
- Compat layer still imported: `@web/owl2/utils` (320 import sites; `useEnv`, `useSubEnv`, `onWillRender`, `useLayoutEffect`
  are bare re-exports of `owl.*`, `render` is `@deprecated`).
- The repo ESLint config sets `no-unused-vars` `args: "none"` and leaves off `no-useless-assignment`,
  `no-constant-binary-expression`, `no-unassigned-vars`, `no-unused-private-class-members`: unused imports, unused locals,
  unreachable code and `debugger` are ~0 in master; the residue is what ESLint is configured not to see and what it cannot know.

## Tools

- `scripts/run_js_local.sh <addon-path> [--include-tests]` runs ESLint with `scripts/eslint.local.config.cjs` (repo config
  untouched; eslint located via `$ESLINT_BIN`, `node_modules/.bin` up the tree, `$ODOO_SRC`, `~/Workspace/odoo`, `npx --no-install`;
  exit 3 with a message when absent). Output: JSON array `{id, file, line, end_line, rule, snippet, confidence, note}`.
  Covers JS-01, 02, 03, 19, 21, 22.
  `no-console` is reduced to `console.log/debug/trace/dir/table` (warn/error are deliberate logging).
- `scripts/scan_owl_templates.py <addon-path> [--roots a,b] [--categories JS-07,...]` maps each `static template = "x"` class to
  its template (plus `t-inherit` extensions and `t-call` closure from all roots), parses classes with a small lexer, and covers
  JS-07, 08, 09, 10, 11, 13. Cross-file confirmation uses `rg -P` (pure-Python fallback is ~6x slower:
  `OBSOLETE_NO_RG=1`). Skips classes whose `extends` chain cannot be resolved (count printed on stderr). Findings in other
  addons' extension templates are not reported against the scanned addon.
  Large addons are slow (mail ~45 s).
- JS-01 from ESLint is mostly hook-shaped parameters: Low. Recall of the template scanner is limited by design
  (a name that also occurs in other files is not flagged).
- Not scripted (recipes below): JS-04, 05, 06, 12, 14, 15, 16, 17, 18, 20, 23.

## Index

- JS-01 Unused function parameter or destructured argument
- JS-02 Unused local, destructured name or dead store
- JS-03 Constant condition, `|| true`, `?? true`
- JS-04 Optional chaining or nullish guard on a guaranteed value
- JS-05 Pass-through override (class or `patch()` member)
- JS-06 Patched member whose base does not exist
- JS-07 State key declared or written but never read
- JS-08 Prop declared in `useProps` but never read
- JS-09 Prop passed to a child that does not declare it
- JS-10 `useService` result or ref never read
- JS-11 Template `this.<member>` missing from the class
- JS-12 Unused `t-set` / orphan template
- JS-13 `static components` entry never rendered
- JS-14 Unused export or constant
- JS-15 Registry key never consumed
- JS-16 Redundant `await` on a synchronous method
- JS-17 Commented-out code
- JS-18 Stale `/** @odoo-module */` header
- JS-19 `console.*` / `debugger` leftover
- JS-20 Legacy / compat / deprecated leftover
- JS-21 Useless return / constructor / self-assign / empty catch / computed key
- JS-22 Unused private class member
- JS-23 Owl 2 idiom leftover


---

### JS-01 Unused function parameter or destructured argument
- **Tier**: T0 detect, T2 to remove
- **Default confidence**: Low
- **What it is**: a trailing parameter (or destructured key) never read: `async <method>({ <a>, <b> } = {}) { this.<other>(); }`. The repo lint disables `args`, so ~1150 exist in non-test code.
- **Detect**: `scripts/run_js_local.sh <addon>` (rule `no-unused-vars`, `args: after-used`, message "is defined but never used").
- **Verify**: callers still pass it; no override, `patch()` or registry callback with a fixed signature; not an overridable hook ("To be overridden" bodies, empty `{}`); not bound with fixed arity; removing means editing all callers.
- **Odoo false positives**: hooks/extension points (an empty `<hookMethod>(<a>, <b>) {}` in `<module>/static/src/<file>.js` meant to be overridden), `Array.map((x, i) =>` positional parameters, template-called methods.

### JS-02 Unused local, destructured name or dead store
- **Tier**: T0
- **Default confidence**: Medium
- **What it is**: `let <name>;` never assigned, `let <list> = [];` overwritten on every path before any read, a destructured name never used. Initialisers like `let <name> = ""` assigned before an unconditional re-assign.
- **Detect**: `run_js_local.sh` (`no-useless-assignment`, `no-unassigned-vars`, `no-unused-vars` "assigned a value but never used").
- **Verify**: the right-hand side has no side effect to keep; the initial value is not needed by a `try/catch/finally` path (ESLint skips some of those); for a dead initialiser check all branches really assign.
- **Odoo false positives**: defensive initialisers kept for readability (style, not obsolete); assignments inside `try` observed by `catch`.

### JS-03 Constant condition, `|| true`, `?? true`
- **Tier**: T0
- **Default confidence**: High
- **What it is**: `x || true`, `x ?? true` where the left side is never nullish, `if (false)`, always-true guards. The branch or the RPC feeding it is dead.
- **Detect**: `run_js_local.sh` (`no-constant-binary-expression`, `no-constant-condition`); recipe `rg -n "\|\|\s*true\b|&&\s*false\b|\?\?\s*true\b|if \((true|false|0|1)\)"`. Also `if (!this.<method>)` where the member is a method that is never called (always truthy): found by hand, T1.
- **Verify**: what the guarded value feeds (templates `t-if`, RPC); the left operand really cannot be falsy/nullish.
- **Odoo false positives**: `x ?? true` is a valid default when `x` can be undefined; `|| false` / `|| 0` are coercions (style).

### JS-04 Optional chaining or nullish guard on a guaranteed value
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: `super.m?.()` / `super.m?.() ?? v` where `m` is defined in a hard dependency of the patching module (the `?.` and the fallback are dead); `this.props.k?.x` where `k` is a required prop; `if (this.env.services.x)` for a service the module hard-depends on.
- **Detect**: `rg -n "super\.\w+\?\." -g '*.js'` (7 hits in master); for props: `useProps` keys without `.optional()` accessed with `?.`; resolve the patched class and ancestors and require the member in a manifest-closure module.
- **Verify**: base member defined in a **hard** dependency (not just the same repo); prop required in `useProps` and every caller passes it (callers: `<Comp k=` / `t-props` / `dialog.add`); public vs backend env for `env.services` guards.
- **Odoo false positives**: `super.m?.()` is right when the base lives only in a soft/optional module (NOT dead when only a module outside the manifest closure defines `m`); real feature detection (`browser.Notification`, `visualViewport`); `this.env.services.website?` in modules that can run without website.

### JS-05 Pass-through override (class or `patch()` member)
- **Tier**: T0
- **Default confidence**: Medium
- **What it is**: a method whose only statement is `[return] [await] super.same(<same params | ...arguments>)`. It adds nothing.
- **Detect**: `rg -nU "\b(\w+)\(([^)]*)\)\s*\{\s*(return\s+)?(await\s+)?super\.\1\(" -g '*.js'` then compare the parameter list with the call arguments; 53 single-super methods, 18 identical-forwarding in master.
- **Verify**: not a documented hook (a forwarding `<hook>()` documented as an extension point is a judgement call); not there to widen visibility or to be patched later; an `@override` doc is not a reason; unused `setup(params, {...})` that only forwards `...arguments` (see JS-01) is the same smell.
- **Odoo false positives**: empty-looking `setup()` that exists so subclasses/patches can call `super.setup()` in a defined order; lifecycle anchors.

### JS-06 Patched member whose base does not exist
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: `patch(Imported.prototype, { m() { super.m(); } })` where neither `Imported`'s `extends` chain nor any other patch defines `m`: stale after a refactor; `super.m()` would throw if reached, or the override is never called.
- **Detect**: resolve `Imported` through its import path (`@mod/..` -> `mod/static/src/..`), walk `extends`, flag `m` defined nowhere else in the repos (47 raw, 12 "defined nowhere else").
- **Verify**: `rg -w m` over odoo + enterprise including `static/tests`, other patches, mixins; the base may have been renamed (`git log -S m`); member added by a sibling patch the check cannot see (that is why "defined nowhere else" is required).
- **Odoo false positives**: members added by another patch in another module; base class from an unresolved import; a getter whose name is listed in a base proxy list is fine (counter-example: the base forwards it by name).

### JS-07 State key declared or written but never read
- **Tier**: T1
- **Default confidence**: High (never read nor written), Medium (written only)
- **What it is**: a key of `this.state = proxy({...})` read nowhere in the class chain, its templates or other files.
- **Detect**: `scripts/scan_owl_templates.py <addon> --categories JS-07`.
- **Verify**: the object does not escape (`...this.state`, `Object.entries(this.state)`, `JSON.stringify`, passed whole as prop/`t-props`, `const {k} = this.state`); no subclass/patch or other-addon template reads it (`rg "\.k\b"`); not a signal/getter of the same name; sub-templates `t-call`'d from other files.
- **Odoo false positives**: objects passed whole to a child (`<Child state="this.state"/>`), keys read by templates of another addon through xpath extensions, keys read by destructuring.

### JS-08 Prop declared in `useProps` but never read
- **Tier**: T2
- **Default confidence**: High (name occurs nowhere else), Medium (callers pass it, nothing reads it)
- **What it is**: a declared prop no code in the class chain/templates consumes: a pure declaration, or a prop callers still pass in vain.
- **Detect**: `scan_owl_templates.py <addon> --categories JS-08` (reads: `props.k`, `props?.k`, `props["k"]`, `{k} = this.props`, `propComputed("k")`, quoted-name consumption by hooks, member exposed by `useProps.static`); classes forwarding `this.props` whole are skipped.
- **Verify**: callers (`<Comp k=`, `t-props`, `dialog.add(Comp, {k})`, registry `extractProps`), subclasses and parent-class templates that read it, view `Props` merging where the declaration is the contract. If callers pass it, remove both sides in one change.
- **Odoo false positives**: props forwarded with `t-props="this.props"`/`...this.props`, props consumed by a parent class template, props read by name via custom hooks (`useForwardRefsToParent`).

### JS-09 Prop passed to a child that does not declare it
- **Tier**: T2
- **Default confidence**: Medium (High when the name occurs nowhere else)
- **What it is**: `<Child someProp="..."/>` where `Child`'s `useProps` has no such key: the value is dropped (or fails Owl validation in dev mode).
- **Detect**: `scan_owl_templates.py <addon> --categories JS-09` (resolves `Alias` through the parent's `static components` -> imported class -> declared keys over the `extends` chain; bails on spreads, `t-props`, dynamic `t-component`, custom prop hooks, `static propsSchema`; skips `class`, `style`, `position`, `t-*`).
- **Verify**: child really is that class (aliases, `t-component`), slot-based props, props of a base class when the schema is spread, other-addon patches adding the prop.
- **Odoo false positives**: `position=` is xpath syntax, not a prop; children using slots or `*` wildcard schemas.

### JS-10 `useService` result or ref never read
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: `this.x = useService("x")` or `x = signal.ref()` where `this.x` is never read in the class chain/templates and the name occurs nowhere else.
- **Detect**: `scan_owl_templates.py <addon> --categories JS-10`; locals: ESLint JS-02.
- **Verify**: subclass/patch reads (`.name` repo-wide: the scanner requires zero other mentions), mixins, a service started only for its side effect (`useService("x")` forcing `start()`: then keep the call, drop the member); refs read from another file (a `<name>Ref` declared in `<component>.js` and read from a sibling `<helper>.js`).
- **Odoo false positives**: common names (`orm`, `notification`) are used elsewhere and never reported; side-effect starts.

### JS-11 Template `this.<member>` missing from the class
- **Tier**: T1
- **Default confidence**: High (name in no JS/XML file), Medium (name occurs elsewhere, never as a member), Low (a member of that name exists in another class/patch)
- **What it is**: the template reads or binds `this.x` but the component chain defines no `x`: the expression is always `undefined`, so a `t-if` is constant and a handler is never bound. Includes the local-`t-set`-read-as-`this.` mistake.
- **Detect**: `scan_owl_templates.py <addon> --categories JS-11` (template via `static template`, plus `t-inherit` extensions and `t-call` closure; members = methods, getters, fields, `this.x =` assignments over the resolved `extends` chain; Owl builtins `props env __owl__ render setup`).
- **Verify**: member added by a patch or mixin in another addon (Low); getters defined by `Object.defineProperty`/`Object.assign(this, ...)` (class skipped); `t-on-*` with inline arrow functions; for local variables check the `t-set`/`t-call` param (`this.<name>` that reads a `t-call` local).
- **Odoo false positives**: soft-dependency members (a base template referencing handlers defined in optional bridge modules: Low); classes with unresolved bases are skipped (count on stderr).

### JS-12 Unused `t-set` / orphan template
- **Tier**: T0 (`t-set`), T2 (orphan `t-name`)
- **Default confidence**: Low
- **What it is**: `<t t-set="x" .../>` whose name is read nowhere in the template; a `t-name` never referenced by `static template`, `t-call`, `t-inherit`, `registry` or `template =` strings.
- **Detect**: per `t-name`, `t-set` names with no other occurrence of the token (56 raw hits); orphan templates: `rg -n "t-name=\"([^\"]+)\"" -o` then `rg -w` the name across js/xml/py.
- **Verify**: skip primary-inheriting templates (they may use parent variables) and templates reading variables of a `t-call` caller; dynamic `t-call="{{...}}"`; `template =` constants in JS; templates compiled by `registry` entries or rendered from Python (`assetsbundle.py`).
- **Odoo false positives**: a `t-set` that only subscribes the render to a signal (`<t t-set="<name>" t-value="this.<signal>()"/>`, commented as such); noisy regex on `t-name`-like attributes.

### JS-13 `static components` entry never rendered
- **Tier**: T1
- **Default confidence**: Medium
- **What it is**: a key of `static components = {...}` (plus its import) that the component's template chain never renders (`<Key`, `t-component="Key"`) and the class never references.
- **Detect**: `scan_owl_templates.py <addon> --categories JS-13` (template chain includes extensions and `t-call`; skipped when the chain has a dynamic `t-component`; any other mention of the key in the class body, including `this.constructor.components.Key`, counts as use).
- **Verify**: inherited templates (a subclass keeps the entry for its parent's template), runtime key lookup (`this.constructor.components[<key>]` picked from a mode name), entries kept so other-addon xpath extensions can use `<X>`, programmatic `Component` use via `useService("dialog").add(X)` needs an import, not an entry. After removal the import becomes unused: remove it too.
- **Odoo false positives**: frequent; see Verify.

### JS-14 Unused export or constant
- **Tier**: T2
- **Default confidence**: Medium
- **What it is**: `export const/function/class Name` whose identifier occurs in no other js/xml file and once in its own file. 16 truly dead in master; 2161 more are used only locally (export keyword unnecessary, low value and noisy).
- **Detect**: `rg -n "^export (const|function|class|async function) (\w+)" ` then count `rg -w Name` over odoo + enterprise including py/xml/tests/assets.
- **Verify**: tour names and assets referenced from Python, `registry` side effects (the file stays, the export may go), dynamic `import()`, public API for third-party modules (`web.core` utilities), `export default`, `unpatch*` helpers (test support: check `static/tests`).
- **Odoo false positives**: names consumed only by Python (e.g. a JS function name referenced from `odoo/odoo/addons/base/models/assetsbundle.py`), downstream repos.

### JS-15 Registry key never consumed
- **Tier**: T2
- **Default confidence**: Low
- **What it is**: `registry.category("fields").add("<widget_key>", ...)` whose key is referenced by no `widget=`/`js_class=`/`tag=`/`useService`/`registry.category(...).get(...)`. fields 15, views 5, actions 6 candidates out of ~1200 keys.
- **Detect**: collect `registry.category("c").add("key", ...)`; whole-word count of `key` (after stripping view-type prefixes `list.`, `form.`...) over js/xml/py/csv/json; count 1 = only the registration.
- **Verify**: `widget=` in XML and Python-generated arch, `ir.actions.client` tags built by concatenation, URLs `/odoo/action-<tag>` (a tag used only from another JS file through a string), Studio-injected widgets, third-party repos, customised databases. Services are auto-started: no `useService` consumer is not dead. A category nobody reads (`registry.category("<category>")` only ever `add`ed to) is a separate smell.
- **Odoo false positives**: system keys by field type (`char`, `date`), SaaS database customisations.

### JS-16 Redundant `await` on a synchronous method
- **Tier**: T2
- **Default confidence**: Low
- **What it is**: `await this.m()` where every definition of `m` in the repos is synchronous and returns no promise. 14 hits in master.
- **Detect**: index methods never `async`/never returning a call or identifier; flag `await this.m(...)` where all repo-wide definitions of `m` are sync.
- **Verify**: no override in another module makes `m` async (hence all definitions repo-wide); the `await` is not there to yield a microtask on purpose.
- **Odoo false positives**: awaiting a sync base method that a downstream override makes async; deliberate tick.

### JS-17 Commented-out code
- **Tier**: T0
- **Default confidence**: Medium
- **What it is**: >= 3 consecutive `//` lines (or a block comment) that look like statements.
- **Detect**: `rg -nU "(^\s*//.*\n){3,}" -g '*.js'` then read; acorn comment extraction is more reliable than regex for block comments (`/*` inside strings/regex such as `"image/*"`).
- **Verify**: documentation snippets with code samples (TS interface docs in comments) are not dead code; a nearby FIXME/legacy note (`// <statement>; // FIXME: some legacy code rely on this`) may be a pending decision; whole files that are nearly all comments still carry imports.
- **Odoo false positives**: JSDoc examples, license headers, generated code.

### JS-18 Stale `/** @odoo-module */` header
- **Tier**: T0
- **Default confidence**: High
- **What it is**: the `@odoo-module` marker is no longer needed in ES-module files; only `@odoo-module alias=...` (test helpers) and `ignore` are meaningful. 75 files in odoo + enterprise.
- **Detect**: `rg -l "@odoo-module" -g '*.js' | xargs rg -L "alias=|ignore"`.
- **Verify**: header carries `alias=` or `ignore`; the file is a legacy non-module script (`/** @odoo-module ignore **/`).
- **Odoo false positives**: files in assets that rely on the transpiler; `ignore` headers.

### JS-19 `console.*` / `debugger` leftover
- **Tier**: T0
- **Default confidence**: Medium (`console.log/debug`), High (`debugger`)
- **What it is**: debug output left in production code. `debugger` and unreachable code are ~0 (lint).
- **Detect**: `run_js_local.sh` (rule `no-console` limited to `log/debug/trace/dir/table`, `no-debugger`).
- **Verify**: not a service worker/PWA log (`<module>/static/src/<file>/service_worker.js`), not a deliberate developer-mode logging helper (a `pretty_console_log`-style file is the tool itself).
- **Odoo false positives**: `console.info/warn/error` are deliberate logging and excluded.

### JS-20 Legacy / compat / deprecated leftover
- **Tier**: T2 (consumers), T3 (version policy)
- **Default confidence**: Low
- **What it is**: Owl 1/2 or legacy-widget compatibility, `@deprecated` APIs, `@todo remove ... version NN` code. Includes the 320 imports of `@web/owl2/utils` (re-exports of `owl.*`) and deprecated fields kept alive (`<member>` with a comment such as "use the this.<signal> signal").
- **Detect**: `rg -n "@deprecated|legacy|compat|backward|@todo.*remove" -g '*.js'`; `rg -l "@web/owl2/utils"`.
- **Verify**: the removal condition in the comment (version, ticket), every consumer of the deprecated symbol (T2), and whether persisted data (old markup, saved states, links in old emails) can still be in the legacy shape.
- **Odoo false positives**: legacy data-format branches (snippet `vxml` versions, saved search states, legacy links stored in old messages) live as long as stored data does; stale docs (a comment describing a legacy registry that no longer exists) are a documentation fix.

### JS-21 Useless return / constructor / self-assign / empty catch / computed key
- **Tier**: T0
- **Default confidence**: Medium (High for `no-unreachable`, `no-self-assign`)
- **What it is**: trailing `return;`, constructor that only calls `super(...)`, `x = x`, `catch {}` around code that cannot throw, `["a"]: v`, redundant boolean cast, duplicate `else if` conditions.
- **Detect**: `run_js_local.sh` (rules `no-useless-return`, `no-useless-constructor`, `no-self-assign`, `no-empty`, `no-useless-catch`, `no-useless-computed-key`, `no-useless-rename`, `no-extra-boolean-cast`, `no-dupe-else-if`, `no-sparse-arrays`, `no-unused-labels`, `no-unreachable`).
- **Verify**: `return;` inside a nested block that is the last statement of the function is removable only if no code follows after refactoring; an empty `catch {}` that swallows on purpose has a comment; `try { this.<map>.get(el)?.(); } catch {}` is a judgement call.
- **Odoo false positives**: `return;` as an early exit before later-added code, intentional empty catch.

### JS-22 Unused private class member
- **Tier**: T0
- **Default confidence**: High
- **What it is**: a `#private` field or method never referenced.
- **Detect**: `run_js_local.sh` (`no-unused-private-class-members`).
- **Verify**: none needed beyond reading the class.
- **Odoo false positives**: none known.
- **Example**: none: 0 hits in master (checked). Kept so the audit does not chase it.

### JS-23 Owl 2 idiom leftover
- **Tier**: T1
- **Default confidence**: Low
- **What it is**: wrappers that exist only for Owl 2 semantics: `toRaw(this.state)` where plain access works, `useState(` around values that are already reactive, `static props`/`defaultProps`, `useRef`, `@web/owl2/utils` helpers duplicating `owl` exports (see JS-20). Master has 0 `useState(` files and 2 comment-only mentions of `static props`; `toRaw` still has 179 occurrences and many are deliberate (writes that must bypass reactivity).
- **Detect**: `rg -n "toRaw\(" -g '*.js' --glob '!**/lib/**'`; `rg -n "useState\(|static (props|defaultProps)\b"`.
- **Verify**: read each `toRaw` for intent (bypass reactivity vs wrapper from the migration); a commit that removed `toRaw` wrappers made obsolete by Owl 3 is the shape to follow (search `git log -S toRaw`); the Owl 3 migration spec skill `owl2-to-owl3-migration-architect` owns the broader migration.
- **Odoo false positives**: `toRaw` to avoid triggering reactive reads/writes, to pass raw objects to third-party libs.
- **Example**: no confirmed obsolete `toRaw` example read in master; a `toRaw` used to write without triggering reactivity is a deliberate use (counter-example).

---

## Summary table

| ID | Tier | Default confidence | One-line |
|---|---|---|---|
| JS-01 | T0/T2 | Low | trailing parameter or destructured key never read (hooks are the main false positive) |
| JS-02 | T0 | Medium | unused/never-assigned local, dead initialiser |
| JS-03 | T0 | High | `\|\| true`, `?? true`, constant condition |
| JS-04 | T1 | Medium | `?.`/`??` on `super` of a hard-dependency method or on a required prop |
| JS-05 | T0 | Medium | override or patch member that only calls `super` with the same args |
| JS-06 | T2 | Medium | `patch()` member whose base member does not exist |
| JS-07 | T1 | High | `proxy` state key never read |
| JS-08 | T2 | High | `useProps` key never read (callers may still pass it) |
| JS-09 | T2 | Medium | prop passed to a child that does not declare it |
| JS-10 | T1 | Medium | `useService`/`signal.ref` member never read |
| JS-11 | T1 | High | template `this.x` with no `x` on the class chain |
| JS-12 | T0/T2 | Low | unused `t-set`, orphan `t-name` |
| JS-13 | T1 | Medium | `static components` entry never rendered |
| JS-14 | T2 | Medium | exported symbol with no other reference |
| JS-15 | T2 | Low | registry key nobody consumes |
| JS-16 | T2 | Low | `await` on a method that is synchronous everywhere |
| JS-17 | T0 | Medium | commented-out code block |
| JS-18 | T0 | High | `/** @odoo-module */` header with no `alias=`/`ignore` |
| JS-19 | T0 | Medium | `console.log`/`debugger` leftover |
| JS-20 | T2/T3 | Low | legacy/compat/`@deprecated` leftover, `@web/owl2/utils` imports |
| JS-21 | T0 | Medium | useless return/constructor/self-assign/computed key/empty catch |
| JS-22 | T0 | High | unused `#private` member (0 hits in master) |
| JS-23 | T1 | Low | Owl 2 idiom leftover (`toRaw`, `useState`, `static props`) |
