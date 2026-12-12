# Framework-Invoked Hooks (Python + JS)

These are methods Odoo dispatches by convention. A method listed here that has
no explicit caller in the codebase is still **live**, because the framework
calls it. `scripts/build_inventory.py` labels each with a `framework_hook` tag;
this file is the reference you load when you need to judge a candidate the
script didn't pre-label.

## Decorator-driven (Python)

A method decorated with one of these is dispatched by the framework. Never
flag it as unused on the basis of "no caller found".

| Decorator | Dispatcher |
| --- | --- |
| `@api.depends(...)` / `@api.depends_context(...)` | `fields.*(compute=...)` |
| `@api.constrains(...)` | SQL-level write/create |
| `@api.onchange(...)` | Form view JS when a field changes |
| `@api.ondelete(...)` | `unlink()` pre-check |
| `@api.autovacuum` | cron `ir.autovacuum` |
| `@api.model_create_multi` / `@api.model` | ORM `create` dispatch |
| `@api.returns(...)` | ORM return-type adapter |
| `@http.route(...)` | Werkzeug router |

## ORM / view hooks on `models.Model` subclasses

A method with one of these names on a class whose bases include `models.Model`,
`models.TransientModel`, or `models.AbstractModel` is framework-dispatched.

- **CRUD & copy**: `create`, `write`, `unlink`, `copy`, `copy_data`, `default_get`
- **Read & search**: `read`, `search`, `search_read`, `search_count`, `fetch`,
  `read_group`, `_read_group`, `_read_group_select`, `_read_group_groupby`,
  `formatted_read_group`, `_read_group_fields_nullify`
- **Display & name**: `_compute_display_name`, `name_get`, `name_create`,
  `name_search`, `_name_search`, `_search`, `_rec_name_fallback`
- **Web & views**: `web_read`, `web_save`, `web_search_read`, `web_name_search`,
  `web_read_group`, `fields_get`, `view_init`, `onchange`, `get_views`,
  `get_view`, `get_formview_id`, `get_formview_action`, `load_views`
- **Lifecycle & access**: `init`, `_register_hook`, `_auto_init`,
  `_setup_complete`, `check_access`, `check_access_rights`,
  `check_access_rule`, `_check_company`, `_table_query`

## Field-callback bindings

A string passed to `fields.X(compute=...)`, `inverse=...`, `search=...`,
`default=...`, `selection=...`, `domain=...`, or `group_expand=...` is a
reference to a method. Example:

```python
name = fields.Char(
    compute='_compute_name',
    inverse='_inverse_name',
    search='_search_name',
    default='_default_name',
    group_expand='_read_group_names',
)
```

The script scrapes these during the inventory pass. When they're written as a
callable (`default=_default_name` without quotes) instead of a string, the
script misses them — verify with:

```bash
rg "default\s*=\s*_default_name\b|selection\s*=\s*_selection_name\b" --type py
```

## Mixin hooks

If a model `_inherit`s one of these mixins, the hooks are dispatched by the
mixin, not by anything in the current module. Never flag a mixin hook as dead.

| Mixin | Common hooks |
| --- | --- |
| `mail.thread` | `_track_subtype`, `_track_template`, `_track_filter_for_display`, `_notify_get_action_link`, `_notify_get_recipients_groups`, `_notify_get_recipients`, `_notify_by_email_add_values`, `_message_post_after_hook`, `_message_get_suggested_recipients`, `_message_get_default_recipients`, `_mail_get_partner_fields`, `_mail_get_message_subtypes`, `_mail_track`, `_get_mail_redirect_suggested_company`, `_get_customer_information` |
| `mail.activity.mixin` | `_read_progress_bar`, `activity_send_mail` |
| `portal.mixin` | `_compute_access_url`, `_get_access_action`, `_get_report_base_filename`, `_get_share_url`, `_portal_ensure_token` |
| `rating.mixin` | `_rating_get_parent_field_name`, `_rating_get_partner`, `_rating_get_operator`, `_rating_apply_get_default_subtype_id`, `_rating_get_access_token` |
| `utm.mixin` | `_get_utm_name_field_values` |

## Dynamic dispatch (Python)

The ORM and many addons use `getattr(self, f"_prepare_{atype}_vals")(...)` or
`getattr(self, f"_get_{mode}_domain")(...)` to pick a method at runtime. Before
flagging a `_prepare_*` or `_get_*_*` helper as dead:

```bash
rg "getattr\([^)]*(_prepare_|_get_)" --type py
rg "f['\"]_prepare_{[^}]+}[^'\"]*['\"]" --type py
rg "f['\"]_get_{[^}]+}[^'\"]*['\"]" --type py
```

If any of those f-strings or getattr calls could resolve to your method's
suffix pattern, classify it **Potentially Unused**, not **Unused**.

## OWL + Odoo view-layer hooks (JS)

Methods with these names on an OWL component or on a view-layer class
(`Controller`, `Renderer`, `Model`, `ArchParser`, `Record`, `Plugin`) are
dispatched by the framework. The inventory tags them `owl` or `view`.

- **OWL component lifecycle**: `setup`, `willStart`, `willUpdateProps`,
  `willPatch`, `willUnmount`, `willDestroy`, `willRender`, `mounted`,
  `rendered`, `patched`
- **View-layer lifecycle commonly overridden in Odoo**: `load`, `notify`,
  `parse`, `_loadData`, `exportState`, `start`, `destroy`

## Overrides of base-class methods

A method on a subclass that has the same name as a method on a base class
(from `web`, `web_gantt`, `mail`, `calendar`, `kanban`, etc.) is **dispatched
by the base class**, not by the module itself. Example:

```javascript
export class <Module>GanttController extends GanttController {
    openDialog(props) { /* overrides base */ }
}
```

`openDialog` has no explicit caller in `<module>`, but `GanttController` calls
`this.openDialog(...)`. Flagging it as dead would be wrong. When the inventory
reports a candidate whose `extends` points to a base class you know, check
the base class with:

```bash
rg "^\s*(async\s+)?<methodName>\s*\(" <path/to/base/class.js>
```

If the base calls it, it's live.
