# Reference Migration Specifications (Owl 2 to Owl 3)

Use these as the gold standard for tone, structure and level of detail. They
are shape-only walkthroughs: module, service, component and file names are
placeholders. The Owl and `@web` API names (`Plugin`, `registry`, `signal`,
`computed`, `onPatched`, `useEffect`, ...) are real.

## Contents
- Example 1: service to plugin and registry decoupling (`<module>`)
- Example 2 (trimmed): module-wide audit analysis and the `onPatched` blueprint (`<module>`)

---

## Example 1: Service to plugin and registry decoupling (`<module>`)

Task <task id>
Specification
Convert the `<service>` service into a plugin

### 1. Core Concept Analysis
- **Current architecture**: `<service>` (in `<module>`) and
  `<service>_<variant>` (in `<extension module>`) define a service whose `start()`
  both initializes helper state and mutates the `formatters` registry
  (`registry.category("formatters").add(...)`).
- **Migration approach**:
  1. Convert the `<service>` service into an Owl 3 `Plugin`.
  2. Extract the formatter registration from the `start` functions of
     `<service>` and `<service>_<variant>` into a standalone custom
     formatter, and remove that side-effect from the service/plugin.

### 2. Where to Make Changes
- `<module>/static/src/services/<service>_service.js` — convert
  `<serviceName>Service` into `<ServiceName>Plugin` (`extends Plugin`); extract
  formatter registration out of `start()`.
- `<extension module>/static/src/services/<service>_<variant>_service.js` — remove
  formatter overrides from the service `start()` and register the custom
  formatter directly in `registry.category("formatters")`.

### 3. Suggested Implementation Blueprint
Create a custom formatter and remove that logic from the service/plugin,
something like this:

```javascript
import { Plugin } from "@odoo/owl";
import { session } from "@web/session";
import { registry } from "@web/core/registry";
import { formatFloat } from "@web/views/fields/formatters";

// 1. Standalone formatter registered directly in the formatters registry
export function format<Thing>(value, options = {}) {
    const factor = session.<session_key> || 1.0;
    return formatFloat(value * factor, options);
}

registry.category("formatters").add("<formatter_name>", format<Thing>);

// 2. Plugin without formatter registry side-effects
export class <ServiceName>Plugin extends Plugin {
    static id = "<service>";

    get factor() {
        return session.<session_key> || 1.0;
    }

    format(value, options = {}) {
        return format<Thing>(value, options);
    }
}
```

---

## Example 2 (trimmed): Module-wide audit (`<module>`)

The checklist lines follow the bullet shapes of `templates/MIGRATION_SPEC_TEMPLATE.md`;
only the analysis and the least obvious blueprint are kept here.

### 1. Core Concept Analysis
- **Derived vs mutable state**: `<ComponentA>` and `<list helper>` compute
  values that depend on reactive props/state (`this.state.value`,
  `<helperMethod>`) or use uncached JS getters (`<getterA>`, `<getterB>`);
  these become Owl 3 `computed` attributes.
- **Unnecessary proxy wrappers**: `<ComponentB>` and `<ComponentA>` wrap one
  or two primitives in `proxy({...})`; scalar `signal()`s simplify
  reads/writes and drop the proxy overhead.
- **Narrowed `onPatched` (rules §3.1)**: `<FormController>` uses
  `onPatched` to detect a `resId` change. Owl 3 only fires it when the
  component's own DOM patches, so this must move to `useEffect`.
- **Mixin deduplication**: `<ViewController>` duplicates logic already
  provided by `<RendererMixin>`.

### Blueprint: `onPatched` as a change watcher

`<file>.js:<line>,<start>-<end>` (`onPatched` rules §3.1 → `useEffect`)
```javascript
// BEFORE
onPatched(() => {
    if (this.model.root.resId !== this.lastResId) {
        this.lastResId = this.model.root.resId;
        this.onRecordChanged(this.lastResId);
    }
});

// AFTER
useEffect(() => {
    const resId = this.model.root.resId;
    if (resId !== this.lastResId) {
        this.lastResId = resId;
        this.onRecordChanged(resId);
    }
});
```
