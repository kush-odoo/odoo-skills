# Probe checklist

Starting points for finding related defects. Each probe is only worth reporting
if it connects to the original root cause and can produce a visible symptom.

## Contents
- Roles and access
- Multi-company
- Create vs write vs other entry points
- Existing vs new records
- Configuration order and defaults
- Relations and cross-record consistency
- Upgrade and migration
- Fix side effects

## Roles and access
- Same flow as internal user without extra groups, as team/manager, as portal or
  public user, and as a user whose record is reached through `sudo()`.
- Record rules: does the rule use `company_id in company_ids` vs `= company_id`?
  Are user-team or follower-based rules affected?
- Field-level `groups=`: value visible/editable in view but blocked on write.
- ACL on related models touched by the flow (access error on a *secondary*
  record created or read by the action, e.g. a log, a sequence, a product).

## Multi-company
- Active company vs record company vs user's allowed companies. Test with one
  company active, then several, then switching mid-flow.
- `company_dependent` fields: value set in company A read from company B.
- `env.company` used inside compute/default/onchange where `record.company_id`
  is meant; `with_company()` missing in create/write/cron.
- Parent/child companies, branches, and shared records with empty `company_id`.
- Cross-company links without `check_company=True` / a domain.
- Sequences, journals, warehouses, pricelists, taxes, currencies chosen from the
  wrong company.

## Create vs write vs other entry points
- Fix applied in `create` only (or `write` only); the other path still buggy.
- `@api.onchange` fix not reached by import, RPC, `copy()`, duplicate, mass edit,
  list-view inline edit, kanban quick create, website/portal forms, email alias
  or API creation.
- `default_get` / context defaults (`default_*`, `active_id`) vs real values.
- Computed stored fields not recomputed when dependencies change (missing
  `@api.depends` entries, including related/company fields).

## Existing vs new records
- Fix corrects new records but leaves historical records wrong (no post-init or
  migration). Compare an old record to one created after the fix.
- Archived records, records in done/cancel state, locked records.
- Records created by other modules, demo data, cron or automated actions.

## Configuration order and defaults
- Setting enabled after records exist; setting disabled afterwards (leftover
  values, stale groups, `implied_ids` not unwound).
- Default in `res.config.settings` (`config_parameter`, group, or related to
  company) vs the model default; settings saved per company vs globally.
- Empty / unset / zero / multi-valued configuration (no team, no responsible,
  no warehouse, several teams).

## Relations and cross-record consistency
- Parent/child (lines vs header, subtasks, variants, chatter followers) diverge
  after the change.
- Sibling modules that override the same method (`super()` order, enterprise
  bridge/`_enterprise` modules, `*_account`, `*_stock`, `*_sale` glue modules).
- Reports, portal pages, emails and exports show a different value than the form.

## Upgrade and migration
- New field/default/rule only for fresh installs; upgraded DB keeps old state.
- XML `noupdate="1"` data or record rules that won't refresh on upgrade.
- Migration script missing, or running before dependent data exists.
- Forward-port differences between stable branches and master.

## Fix side effects
- Does the fix change a public method signature, a default others depend on, or
  widen/narrow a domain or rule?
- Other companies or users now see/lose records.
- Performance: extra search per record in a loop, `sudo()` added to silence an
  access error (hides a leak instead of fixing it).
- Tests: which existing flows assert the old behavior.
