---
name: odoo-code-cleanup
description: >-
  Find dead and obsolete code in Odoo addons (Python, JS/Owl, XML/QWeb,
  SCSS/CSS): whole methods, overrides, patch() members, routes and registry
  entries nothing references (class/model-aware), and obsolete lines inside
  live code such as always-true guards, dead branches, write-only variables,
  unused props/t-set/SCSS variables, stale version gates, compat shims and
  "remove in master" leftovers. Use when the user asks to find dead, unused or
  obsolete code, check whether a method or line is still needed or safe to
  remove, or clean up a module, file, method or diff after a refactor.
---

# Odoo code cleanup

Two modes, each with its own guide, scripts and references. Read only the
guide of the mode the request needs; each one is a complete workflow.

| Mode | The question | Read |
| --- | --- | --- |
| **methods** | Is this *whole* method, override, `patch()` member, route or registry entry still referenced? | `methods/GUIDE.md` |
| **lines** | Inside code that is alive, is this line, branch, condition, variable, prop, attribute or CSS rule obsolete? | `lines/GUIDE.md` |

Pick by granularity: "is X used / safe to delete" about a method, or "find
unused methods", is **methods**; anything below a method (guards, branches,
locals, kwargs, props, `t-set`, selectors, version gates, markers) is
**lines**. For a full cleanup of a module, run **methods** first, then
**lines** on what survives: removing a dead method first avoids reporting
dead lines inside it.

Paths in a guide are given from this skill's folder (`methods/scripts/...`).
Paths inside a mode's `references/` files are relative to that mode's folder.

## Shared rules

- Skip generated and vendored paths, because hits there are never real
  callers: `__pycache__`, `.git`, `node_modules`, `i18n/`, `static/lib/`,
  `static/description/`, `doc/`. The scripts already do; pass the same globs
  to any manual `rg`.
- Read tests separately from production code: a reference only from tests
  does not keep code alive, but the tests must be listed with the finding.
- A scanner or grep hit is a candidate, not a finding. Report evidence and a
  confidence, and never edit files unless the user asks for the cleanup.
- Read the current version from the repo, never assume it, and get the
  minimum supported version from the user. Without it, version gates and
  compat shims are Low confidence, never dead.
- Read `lines/references/false_positives.md` before reporting any line
  finding.

`methods/AUTHORING.md` and `lines/EVIDENCE.md` are for maintaining the
scripts; an audit does not need them.
