# Cross-cutting False Positives

Read before reporting any finding. These hazards apply across languages; each
category in `categories_*.md` lists its own on top of these.

## 1. Odoo resolves things dynamically

| Hazard | Where it bites | Rule |
| --- | --- | --- |
| **Registries** (`registry.category(...).add(key, ...)`) | JS keys, components, services, fields, views, actions | A key with no `.get(key)` in code may still be consumed by an XML attribute (`widget=`, `js_class=`, `tag=`), a client-action URL (`/odoo/action-<tag>`) or another module. Check XML and other addons before calling it unused. |
| **String-built names** | Python (`getattr(self, f"_x_{y}")`, `'_compute_%s'`), JS (`o_field_${widget}`), xmlids built by concatenation, `t-call="{{...}}"`, dynamic `t-component` | If any dynamic construction could produce the name, the candidate is at most Low confidence. |
| **Hook and decorator dispatch** | `@api.depends`, `@api.onchange`, `@api.constrains`, `_compute_*`, `_inverse_*`, `_search_*`, `_default_*`, cron and button methods named in XML | Never call an argument, local or line dead because the method "has no caller"; the caller is the framework. See `the methods mode of odoo-code-cleanup/references/framework_hooks.md`. |
| **Implicit xmlids** | `<cron>`, `<menuitem>` children, warehouse locations, `*_product_template`, csv-defined ids, `ir.model.data` created in Python | Strip the `module.` prefix before counting references. A record with no visible reference may be referenced by an id you cannot see. |
| **Model-switching nodes** | `<groupby>`, x2many sub-views, xpath into `/list`, `t-call` into another model's template | The node runs on the related model. Resolve the model before judging a field, button or method as missing. |
| **Inheritance** | Overrides, `patch()`, `_inherit` extension, inherited templates | A state key, prop, `static components` entry, `t-set` or variable unread in the file may be read by a subclass, a patch or an inheriting template in another module. |
| **Soft dependencies** | `'x' in self.env`, `env.ref(..., raise_if_not_found=False)`, `super().x?.()` | A guard is redundant only if the guarded module is in the **hard dependency closure** of the module. Otherwise it is the whole point of the line. |
| **Deletable data** | `env.ref(..., raise_if_not_found=False)` on non-protected records | Users can delete data records, so the guard is not dead. Protected records (`noupdate` plus constraints, or in a hard dependency with `ondelete` restrictions) are different. |

## 2. The code is part of an interface

- **Public methods and routes**: reachable over RPC or HTTP from outside the
  repo. Their arguments, kwargs and return shape are contract. Parameters
  with no use are Low confidence.
- **Extension points**: methods, mixins, `!default` SCSS variables, mixins and
  placeholders, registry categories, hooks documented for other modules.
  Unused inside the repo does not mean unused.
- **Stable data keys**: context keys, `ir.config_parameter` keys and xmlids
  can be set by user code, other databases or external modules. A key set but
  never read inside the repo is a candidate for a *downstream* module, not
  proof of waste. Report with the caveat.

## 3. Version and branch

- Verdicts are valid for **one branch**. State it. A compat shim dead on
  master can be live on a supported stable branch, and a forward-ported line
  may exist only to keep a diff small.
- Version gates (`version_gte`, `version_info`) in upgrade scripts depend on
  the script's own version and the minimum supported version. A gate with a
  version at or below the script's own is always true; a gate for a version
  above the target is always false. Without the minimum supported version,
  scripts in `0.0.0/` are undecidable.
- `# TODO remove in master` is a strong signal only when the repo is on
  `master`; on a stable branch it is a statement about a future version.

## 4. Side effects hide in "redundant" code

Do not call a line redundant until you have excluded these:

- A property or attribute access that raises (`record.field`, `self.env.company`).
- `sudo()`, `with_user`, `with_company` or `with_context` that changes the
  environment for the next call, even if the result looks unused.
- `ensure_one()` as the only guard of a singleton invariant.
- A `super()` call in a mixin chain: removing a pass-through override can
  change the MRO position other overrides rely on. Check decorators on the
  override too (`@api.model`, `@api.depends`, `@api.ondelete`).
- Writes to an accumulator, cache or `self.env.cache`, or an assignment whose
  right-hand side has side effects (`x = self.create(...)`, `x = list(gen)`).
- Reading a value for the effect of loading it (prefetch, `mapped` to warm
  the cache): rare, but check the comment.

## 5. CSS and templates are consumed from places you did not search

- **Stored HTML**: website pages, mass mailing, knowledge, email templates and
  snippets keep CSS classes in the database (`o_bg_img_opt_*`, `o_anim_*`,
  `jumbotron`). A class with no emitter in code may be emitted by user content.
- **Report / PDF bundles** render with an old wkhtmltopdf: `-webkit-box`,
  `-webkit-calc`, `zoom` and prefixed declarations are live there. Check the
  bundle the file belongs to in the manifest before calling a prefix obsolete.
- **User-generated assets**: `user_custom_*` SCSS comes from `ir.asset`
  records and database content, and `*_company_report.scss` is generated at
  runtime. A file not in a manifest may still be loaded through `ir.asset`
  XML, a JS loader, or `data-vcss` on a snippet.
- **Fallback duplicates are deliberate**: two declarations of the same
  property in a rule where the first is a fallback (`dvh`, `lvh`, `color-mix`,
  `-webkit-` followed by the standard property) are not duplicates.
- **Bootstrap component variables** (`--accordion-*`, `--card-*`) are read by
  library CSS, not project code.
- **Bundle order, not imports**, controls SCSS visibility (Odoo has almost no
  `@import` between project files). Variable and mixin usage must be checked
  per bundle set.

## 6. Searching correctly

- Search **word-bounded** over every file type: py, js, xml, csv, scss, css,
  json, md, and `static/tests` plus `tests/` as separate test hits.
- Search the **whole workspace** (community, enterprise, upgrade, custom
  addons) for anything an extension point or public name could reach.
- Scanners are tier-0 filters. A repo-wide `rg -w` is the T2 check; a
  repo-wide count of file-local constants is mostly noise (`const.py` files
  are used as `const.X` elsewhere).
- Test code that still uses a thing does not make it live; list those tests
  and report **Test-Only** consumption separately, as the dead-code skill does.
