# Class/Model-Aware Reference Resolution

The core rule: **a method-name hit is not a reference unless you can resolve
the receiver to the class or model that owns the method you're checking.**

Three different Odoo models can each define `<method>`. A grep for
`<method>` across the codebase tells you nothing until you know which
class or model owns each hit. This guide covers the resolution patterns for
Python, XML, and JS so the reference-scan pass counts hits against the right
definition.

## What does not count as a reference

- A definition of the same name, on this class or any other.
- A `super().name(...)` or `super.name(...)` call. It only says that an
  override exists. If every hit for a name is a definition or a `super` call,
  nothing invokes the chain and all of its links are dead.
- A hit in a comment or in a commented-out XML node.
- A hit in `tests/` or `static/tests/`. Record it, because it makes the
  method Test-Only, but it does not make the method Used.

`scripts/count_references.py` applies these rules when it builds the
shortlist.

## Routes

A method under `@http.route(...)` or `@route(...)` is dispatched by the
router, so it never has a Python caller. It is alive when something links to
its URL: a template `href`, a JS `fetch` / `rpc` / redirect, a Python
`access_url` or redirect string, or a mail template. A route decorated with
a bare `@route()` inherits the parent's URL and is an override, not a new
endpoint. When nothing links to a declared URL, report the route and note
that external links cannot be ruled out.

## Python call-site patterns

For every method `cls.method_name`, compile this list of candidate call sites
from `rg` and then resolve each one:

```bash
# Explicit model routing — strongest signal.
rg "self\.env\[['\"](?P<model>[^'\"]+)['\"]\](?:\.[a-zA-Z_]+\([^)]*\))*\.method_name\b" --type py
# self-routing — need to know the enclosing class's model.
rg "\bself\.method_name\(" --type py
# super-routing — resolves to a parent class's method_name.
rg "super\(\)\.method_name\(" --type py
# record-variable routing — need to look at the assignment.
rg "\b\w+\.method_name\(" --type py
# getattr dynamic dispatch (needs manual review).
rg "getattr\([^)]*['\"]method_name['\"]" --type py
rg "getattr\([^)]*method_name" --type py
```

### Resolving each hit

| Pattern | Resolve to |
| --- | --- |
| `self.env["m"].method()` | model `m`. If `cls._name == "m"` **or** `"m" in cls._inherit`, it's a reference to `cls.method`. |
| `self.env["m"].sudo().method()` / `.with_context(...).method()` / `.search(...).method()` | model `m` (chained ORM calls preserve the model). |
| `self.env["m"]._for_xml_id(...)` | returns an action descriptor, not a recordset — not a method call on `m`. |
| `self.method()` | enclosing class's `_name` (and every class whose `_inherit` includes it). |
| `super().method()` | the class's `_name` / first `_inherit` entry — same family, parent implementation. |
| `recordset_var.method()` where `recordset_var = self.env["m"].search(...)` | model `m`. The assignment is the resolver — scan the same function body. |
| `recordset_var.method()` with no local assignment visible | ambiguous; classify as a hit against every class with that method, mark **Potentially Unused** if that's the only hit. |
| `getattr(x, "method")()` or `getattr(x, f"_prepare_{k}")(...)` | unresolvable without runtime info; classify as **Potentially Unused**. |

### `_inherit` chain

Methods defined on `_inherit = "<model>"` classes are part of the same
`<model>` dispatch chain as `_name = "<model>"`. Build the chain per
model before resolving `super()` or `self.` hits:

```
<model>:
    - odoo/addons/<base_module>/models/<file>.py :: <ModelClass> (_name = "<model>")
    - odoo/addons/<extension_module>/models/<file>.py :: <ModelClass> (_inherit = "<model>")
    - enterprise/<enterprise_module>/models/<file>.py :: <ModelClass> (_inherit = ...)
```

A call to `super().<method>()` from the enterprise override resolves to
the top-most override in the chain above it, ultimately reaching the base
`_name` class. If the base class no longer defines `<method>` and no
intermediate override does either, the override is an **orphaned super()
override** — flag it.

## XML button / view routing

`<button name="X" type="object"/>` inside a view record is a reference to the
Python method `X` **on the model declared by that view's `<field
name="model">`**.

```xml
<record id="view_x_form" model="ir.ui.view">
    <field name="model"><model></field>          <!-- this is the model the buttons route to -->
    <field name="arch" type="xml">
        <form>
            <button name="<method>" type="object"/>   <!-- -> <model>.<method> -->
        </form>
    </field>
</record>
```

Resolution recipe:

1. For every `<button name="X" type="object"/>` (and for `<field name="X"
   type="object"/>` with buttons, and for server actions that invoke a method
   on `model_id`), walk up to the enclosing `<record>` and read its `<field
   name="model">`.
2. If the view is a `mode="extension"` override of another view, follow the
   `inherit_id` and read the parent's model if this record has no model field.
3. Map `(model, X)` to the inventory's `(model → class → methods)` index to
   decide which definition(s) the button targets.

A `<button name="%(xml_id)d" type="action"/>` is a reference to an action
record, not to a method — it's out of scope for this skill (Python/JS methods).

## Server actions, crons, QWeb reports

```xml
<record id="my_cron" model="ir.cron">
    <field name="model_id" ref="model_<model_underscored>"/>
    <field name="state">code</field>
    <field name="code">model.<method>_scheduled()</field>
</record>
```

The `code` runs in an Odoo environment where `model` is `env["<model>"]`.
Any `model.method()` call inside is a reference to that method on
`<model>`.

QWeb reports can call methods via `t-esc="doc.foo()"` or
`t-call="module.template"`. Scan report templates with the report's `model`:

```xml
<record id="paper_report" model="ir.actions.report">
    <field name="model"><model></field>
    <field name="report_name">module.report_template</field>
</record>
```

`doc.foo()` inside `module.report_template` is a reference to `<model>.foo`.

## JS → Python RPC

```javascript
this.orm.call("<model>", "<method>", [this.resId]);
this.orm.silent.call("<model>", "<method>", [this.resId]);
this.orm.read("<model>", ids, ["name"]);          // not a method call
rpc("/web/dataset/call_kw/<model>/<method>", {...});
```

Patterns to scan:

```bash
rg "orm\.(silent\.)?call\(\s*['\"]<model>['\"]\s*,\s*['\"]<method>['\"]"
rg "call_kw/<model>/<method>\b"
```

Both tie the call to a specific model — resolve against the inventory exactly
like `self.env["m"].method()` on the Python side.

## JS method dispatch inside a class

```javascript
class Foo extends Bar {
    onClick() { this.doSomething(); }
    doSomething() { /* ... */ }
}
```

`this.doSomething()` inside `Foo` is a reference to `Foo.doSomething` (or a
`doSomething` inherited from `Bar` if `Foo` doesn't declare one). For every
candidate method `C.m`, scan:

```bash
# Inside its own class body — direct same-class call.
rg "this\.m\b" <file-of-C>
# Across subclasses — via extends.
rg "class \w+ extends C\b" --type js        # find subclasses
# Via patch — super call that walks up to C.
rg "super\.m\b" --type js
```

QWeb (`static/src/**/*.xml`) also calls methods — look for event bindings and
expressions bound to the component class the template is paired with:

```bash
rg "t-on-[a-z-]+=['\"][^'\"]*\bm\b"              # event handlers
rg "\.bind=['\"]m['\"]"                           # prop callbacks
rg "t-(out|esc|if|elif|foreach|set|value|att)[^=]*=['\"][^'\"]*\bm\b"
# Getters appear as the bare identifier in QWeb, without parentheses.
```

The template that pairs with a component is `static template = "..."` on the
class — the inventory records this.

## `patch()` blocks

```javascript
patch(ResourceModel.prototype, {
    setup() { super.setup(); /* ... */ },
    _computeExtra() { /* ... */ },
});
```

- If the member calls `super.X()`, it **overrides** `X` on `ResourceModel`.
  Verify `X` still exists on `ResourceModel` (or its parent chain). If not,
  it's an **orphaned patch override** — flag it.
- If it does NOT call `super`, it **adds** a new method. Verify at least one
  call site exists. If none does, it's a **dead patched helper** — flag it.

## Registry-mediated dispatch

```javascript
registry.category("fields").add("slot_state_selection", slotStateSelectionField);
```

This registration is live iff something consumes `"slot_state_selection"`
through its category's convention:

| Category | How it's consumed |
| --- | --- |
| `fields` | `<field name="..." widget="<key>"/>` in XML views |
| `view_widgets` | `<widget name="<key>"/>` in XML views |
| `views` | `<form|list|kanban|gantt|calendar|pivot|graph js_class="<key>">` or re-registered via `.get("<key>")` |
| `actions` | `ir.actions.client tag="<key>"` or `doAction("<key>")` in JS |
| `services` | `useService("<key>")`, `env.services.<key>`, or dep lists |

For every registry entry in the inventory, scan for the matching consumption
pattern. No consumer anywhere ⇒ dead registration (and the class it points to
is unreachable through this channel).
