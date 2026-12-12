<TASK_ID>
Specification
<High-level summary, e.g. Convert X service into a plugin / OWL 3 conversion for module_name>

> Note: Check if the points below are still valid because the framework JS team also actively works on OWL 3 conversion. If you find other things to do in the components inside `<module_name>`, don't hesitate to add some points in this task so we know what we have done in this task.

### 1. Core Concept & Structural Analysis
- **Services & Registries**: <Can any service become an Owl 3 `Plugin`? Do any `formatters`/`parsers` registry side-effects in `start()` need extracting?>
- **Reactivity (`proxy` / `useState` → `signal` / `computed`)**: <Where single-key/two-key proxies or getters become `signal()` / `computed()`>
- **Lifecycle Hooks & Mixins**: <`onPatched` (section 22) state-watching logic that must move to `useEffect`; duplicated view/controller logic that can use a mixin>

### 2. Where to Make Changes (`file:line` Checklist)
- `<path/to/service.js>:<start>-<end>` — Convert `<service_name>` service into a plugin; extract `<registry_category>` registration from `start()` into a standalone helper.
- `<path/to/component.js>:<start>-<end>` — single-key `proxy({ <key>: <val> })` → `signal(<val>)`; `<getterA>`/`<getterB>` getters → `computed`.
- `<path/to/component.js>:<start>-<end>` — two-key proxy → two signals; `<toggleMethod>` → `this.<sig>.set(!this.<sig>())`.
- `<path/to/component.js>#L<line>` — `this.state.<prop>` or `<methodName>` in `<ComponentName>` could be replaced by a `computed` attribute.
- `<path/to/controller.js>:<start>-<end>` — `onPatched` used to detect a `<resId/state>` change. OWL 3 narrowed `onPatched` (section 22) → `useEffect`.
- `<path/to/controller.js>:<start>-<end>` — Remove duplicated code and use `<MixinName>` instead.

### 3. Suggested Code Blueprints
```javascript
// Concise Before/After snippets for complex refactors
```
