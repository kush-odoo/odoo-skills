# Owl 2 to Owl 3 Migration Rules

## Contents
1. Reactivity conversion matrix
2. Service to plugin and registry decoupling
3. Lifecycle hook migration
4. Props, refs and QWeb template rules

## 1. Reactivity conversion matrix

| Legacy Owl 2 / transitional pattern | Owl 3 primitive | Transformation |
| :--- | :--- | :--- |
| Single-key `useState` / `proxy` | `signal(initial)` | Before: `this.state = proxy({ dashboardValues: null });`<br>After: `dashboardValues = signal(null);`<br>Read: `this.dashboardValues()`<br>Write: `this.dashboardValues.set(v)` |
| Two or three independent scalar keys | several `signal()` fields | Before: `this.state = proxy({ isFocused: false, value: 0 });`<br>After: `isFocused = signal(false); value = signal(0);`<br>Toggle: `this.isFocused.set(!this.isFocused())` |
| Derived state key or JS getter | `computed(() => ...)` | Before: `get demoClass() { return this.showDemo ? "o_demo" : ""; }`<br>After: `demoClass = computed(() => this.showDemo() ? "o_demo" : "");`<br>Read: `this.demoClass()` |
| Writable derived value | `computed(getter, { set })` | `val = computed(() => this.raw() * 2, { set: (v) => this.raw.set(v / 2) });` |
| Async load (`onWillStart` + `onWillUpdateProps`) | `asyncComputed(async () => ...)` | `records = asyncComputed(async () => this.orm.searchRead("model", [["id", "=", this.props.resId]]));` |
| In-place mutated array / map / set / dict | `signal.Array` / `signal.Map` / `signal.Set` / `signal.Object` | `items = signal.Array([]);` `selectedIds = signal.Set();` `recordsById = signal.Map();` |
| Deeply nested mutable object | `proxy(obj)` | `state = proxy({ tree: { filters: { active: true } } });` |

## 2. Service to plugin and registry decoupling

### When a service becomes a `Plugin`
- Owl 2: shared state and utilities live in `registry.category("services")`,
  consumed with `useService("name")`.
- Owl 3: shared state and scoped/global services are `Plugin` classes
  (`import { Plugin, usePlugin } from "@odoo/owl"`).
- Convert a service when it exposes reactive state, configuration or domain
  methods to components.

### Decouple registry additions from `start()`
- Anti-pattern: a service's `start(env, deps)` adds entries to
  `registry.category("formatters")` (e.g. a `<service>` service
  and its `<service>_<variant>` extension both registering formatters).
- Best practice:
  1. Convert the stateful/helper part of the service into a `Plugin`.
  2. Move the `registry.category("formatters").add(...)` call out of the
     service/plugin into a standalone module-level registration.
- Why: a plugin that mutates global registries at boot hides a side-effect in
  what should be a pure state/behavior unit, and ties registry content to
  plugin instantiation order.

## 3. Lifecycle hook migration

1. **`onPatched` narrowing to `useEffect` / `useOnChange`**
   - Rule: Owl 3 fires `onPatched` only when the component's own DOM is patched.
   - Symptom: code using `onPatched` to detect a changed `this.model.root.resId`,
     prop or state value stops firing when the change only touched a child
     component or non-DOM state.
   - Fix: replace `onPatched(() => { if (this.resId !== ...) ... })` with
     `useEffect(() => { const resId = ...; ... })` or `useOnChange()`.
   - Keep `onPatched` only when measuring or fixing up the component's own DOM
     after a repaint.

2. **`useEffect` signature**
   - Owl 2: `useEffect((dep1) => { ... }, () => [this.state.dep1]);`
   - Owl 3: `useEffect(() => { const d = this.dep1(); ... });`
     No dependency array; signals/computeds read in the body are tracked.

3. **`onWillUpdateProps`: still there, rarely needed**
   - It is exported on 20.0 and master, and core still calls it. Keep it for work that must
     finish before the new props are rendered; code that only derives a value moves:
   - Owl 2: `onWillUpdateProps(async (nextProps) => { if (nextProps.id !== this.props.id) { ... } });`
   - Owl 3: use `props = useProps(...)` and read `this.props.id` inside
     `computed()`, `asyncComputed()` or `useEffect()`.

4. **`onWillRender` / `onRendered`**: pre-render calculations become
   `computed()`; post-render logic goes to `onMounted` / `onPatched`.

5. **`status(component)` removal**
   - Owl 2: `if (status(this) === "mounted")` / `status(this) !== "destroyed"`
   - Owl 3: removed (`v3.0.0-alpha.50`). Use `Scope.isDestroyed()` or `Scope.run()`.

## 4. Props, refs and QWeb template rules

### Props (`static props` to `useProps`)
```javascript
// Owl 2
static props = {
    teamId: Number,
    title: { type: String, optional: true },
};
static defaultProps = {
    title: "Default",
};

// Owl 3
import { Component, useProps, types as t } from "@odoo/owl";
class MyComponent extends Component {
    props = useProps({
        teamId: t.number(),
        title: t.string().optional("Default"),
    });
}
```

### DOM refs (`useRef` to `signal.ref`)
```javascript
// Owl 2
this.inputRef = useRef("input");
onMounted(() => this.inputRef.el?.focus());
// XML: <input t-ref="input"/>

// Owl 3
inputRef = signal.ref();
onMounted(() => this.inputRef()?.focus());
// XML: <input t-ref="this.inputRef"/>
```

### QWeb directives
- Explicit `this.`: component properties and methods in XML start with `this.`
  (`<span t-out="this.title()"/>`). Loop variables (`t-as="item"`) and `t-set`
  locals do not.
- Output: `t-esc` becomes `t-out`.
- Slots: `<t t-slot="name"/>` becomes `<t t-call-slot="name"/>`.
- `t-model`: `t-model="this.mySignal"` for signals,
  `t-model.proxy="this.state.field"` for reactive proxies.
