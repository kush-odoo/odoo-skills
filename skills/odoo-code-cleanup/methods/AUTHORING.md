# Authoring & Maintaining the Odoo Dead Code Skill

## File layout

```
the methods mode of odoo-code-cleanup/
├── SKILL.md                    # entrypoint: workflow + pointers
├── scripts/
│   ├── build_inventory.py      # AST (Python) + structural parse (JS) → inventory JSON
│   ├── count_references.py     # inventory + prod/test reference counts → shortlist JSON
│   └── git_archaeology.sh      # git log -S helper, only for Unused / Test-Only
├── references/                 # loaded on demand from SKILL.md
│   ├── framework_hooks.md
│   ├── reference_resolution.md
│   └── classification_and_output.md
└── AUTHORING.md
```

Scripts do what used to be many `rg` passes; reference docs hold judgment
rules that need prose. SKILL.md stays small so the baseline token cost of
loading the skill is low; references load only when the agent needs the
detailed rules to judge a candidate.

## Adding a framework hook

When you discover an Odoo convention the inventory script doesn't tag yet
(a new mixin, a new web-layer dispatcher, a new decorator), update both:

1. `scripts/build_inventory.py` — add the method name or decorator to
   `FRAMEWORK_ORM_HOOKS`, `FRAMEWORK_DECORATORS`, `MIXIN_HOOK_NAMES`, or
   `FRAMEWORK_JS_HOOKS`. The `_classify_py_hook` / `_classify_js_hook`
   function then stamps it onto the method automatically.
2. `references/framework_hooks.md` — add a row to the matching table so the
   agent reading the reference sees the same catalog.

Keeping the two in sync matters: the script filters silently; the doc
explains *why*. Prefer a short rule the script can enforce; keep prose for
the gray areas (public methods that are RPC-reachable, dynamic dispatch).

## Adding a reference pattern

When a new call shape shows up in Odoo (a new RPC endpoint, a new JS hook
form, a new XML binding), add it to `references/reference_resolution.md`
under the matching section (Python call sites, XML button routing, QWeb
report model context, JS → Python RPC, JS method dispatch, patch, registry).
Include:

- The pattern's shape as a one-line `rg` recipe.
- How to resolve each hit to a specific class / model.
- A failure mode the resolver should flag.

Only extend the inventory script with a parser for the new pattern if the
agent would otherwise need to issue many rg calls for it. Patterns that
already fit the existing rg recipes don't need script changes.

## Testing a change

The easy smoke test is to re-run the inventory on a known-interesting module
and spot-check:

```bash
python3 scripts/build_inventory.py <path/to/module> --candidates-only --pretty \
    | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['stats'])"
```

A sudden drop or jump in `python_methods` or `js_methods` between two runs
of the same module means the parser lost a class or picked up a false one —
investigate before shipping.

## Writing style

- Explain *why* a rule is a rule. The agent should be able to judge a case
  the rule didn't anticipate.
- Keep examples schematic. Don't hardcode line numbers from live repos in
  reference files; use schematic ones.
- Do not re-introduce a "every phase gets its own file" structure. The
  inventory script replaces most of what those phases used to describe, and
  the classification taxonomy in `classification_and_output.md` replaces the
  per-stack guideline files.
