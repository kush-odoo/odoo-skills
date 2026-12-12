---
name: odoo-service-scope
description: >-
  Domain expert for the Odoo services scope (enterprise 20.0 and master): Planning and its sale, rental, POS,
  subscription and WhatsApp bridges; Field Service on planning shifts; Helpdesk with its website, livechat,
  SLA and after-sales (refund, return, repair, coupon) modules; Timesheets (grid, validation, timer,
  Timesheet Assistant, billing) and the helpdesk timesheet bridges; Project enterprise (gantt scheduling,
  holidays, budget, assets, payroll, subscription, renting, appointment). Explains how each flow works, the
  traps that keep producing bugs, what else to check when you change something, and which tests to run;
  ships scripts to relearn the scope from the current code. Use for any bug, feature, review, test or
  forward-port touching planning, shifts, interventions, helpdesk tickets, SLA, timesheets, the timer,
  project gantt or any module listed in scripts/scopes.json.
---

# Odoo services scope

One guide per sub-scope. Read the guide of the modules you touch, and the cross-cutting traps below for
every change. The guides describe behaviour and traps that last; method names in them are pointers.
**Confirm any name on your branch before relying on it** (`scripts/scope_map.py --method <name>`).

| Modules (full list in `scripts/scopes.json`) | Guide |
| --- | --- |
| `planning`, `planning_attendance`, `whatsapp_planning`, `sale_planning`, `sale_project_forecast`, `project_timesheet_forecast_sale`, `planning_sale_subscription`, `sale_renting_planning`, `pos_sale_planning` | `scopes/planning.md` |
| `planning_field_service*`, `helpdesk_planning_field_service*`, `project_timesheet_forecast_field_service_sale` | `scopes/field-service.md` |
| `helpdesk`, `helpdesk_sms`, `helpdesk_holidays`, `crm_helpdesk`, `website_helpdesk*`, `helpdesk_sale`, `helpdesk_account`, `helpdesk_stock*`, `helpdesk_repair`, `helpdesk_sale_loyalty` | `scopes/helpdesk.md` |
| `timesheet_grid*`, `sale_timesheet_enterprise*`, `sale_subscription_timesheet`, `helpdesk_timesheet*`, `helpdesk_sale_timesheet` | `scopes/timesheet.md` |
| `project_enterprise*`, `project_holidays`, `project_helpdesk`, `project_account_*`, `project_hr_payroll_account`, `project_mrp_workorder_account`, `project_sale_subscription`, `sale_renting_project`, `website_appointment_sale_project` | `scopes/project.md` |

A guide that does not exist yet: build it with `RELEARN.md` before relying on memory.

## Cross-cutting traps (every sub-scope)

Each one shows up again and again in the fix history of this scope.

1. **The record's company, not the active one.** A record with its own `company_id` (ticket, team, shift,
   task, timesheet) takes calendars, UoM, settings and defaults from that company. `self.env.company` is the
   company the user happens to have active; with several companies ticked it is the wrong one. Test with a
   user whose allowed companies differ from the record's, and with two companies ticked.
2. **Users without HR rights.** Planning users, helpdesk agents and portal users usually cannot read
   `hr.employee`. Read `hr.employee.public` (or the record's own related fields), and never fix an
   AccessError with a blind `sudo()`. Every send, publish, auto plan, reassign or assign action needs a test
   as a user without HR rights. When one of these flows breaks, check its sister flows.
3. **Working time is not one thing.** A resource can have a regular calendar, flexible hours, no calendar
   (fully flexible), a duration-based calendar (works N hours on a day, at any hour), time off, public
   holidays of its company, and contracts that start and end. Hours, conflicts, recurrence, auto plan,
   progress bars and SLA deadlines all depend on this. Test the regular, flexible, fully flexible and
   duration-based cases when you touch hours.
4. **Timezones.** Datetimes are stored in UTC. Defaults and display follow the user's tz; hours and work
   intervals follow the resource's or employee's tz; reports and mails follow the recipient's. Bugs come from
   mixing them: night shifts, 24/7 calendars, DST in recurrences, a manager in another tz than the employee.
5. **Portal and public routes.** Routes reached with a token or by a portal user often write with `sudo()`
   after a check. Check the access check comes first and the sudo write touches only that record's allowed
   fields.
6. **Security files on master.** Access rights live in `security/ir.access.csv` (operations and domains
   together), not in `ir.model.access.csv` plus `ir.rule` records. Read the module's actual files.
7. **Bridges override the core.** Most behaviour of a flow is spread across auto-installed bridge modules.
   Before changing a method, list who overrides it (`scripts/scope_map.py <scope> --overrides` or
   `--method <name>`) and run their tests too.

## Learn and relearn

The code changes; the scripts read it fresh. All are read-only, stdlib, and take a scope name or module names.

| Need | Command (`python3 -I -B <skill>/scripts/...`) |
| --- | --- |
| Which modules, what they depend on, what models they touch | `scope_map.py <scope>` |
| Who overrides which method | `scope_map.py <scope> --overrides`, `scope_map.py --method <name>` |
| What the tests and tours say the flows are | `test_flows.py <scope or module> [--grep word] [--full]` |
| Where bugs keep happening, by theme | `fix_patterns.py <scope> [--grep word] [--since "1 year ago"]` |
| Is this guide still true on my branch | `drift_check.py [scopes/<guide>.md]` |

Checkouts are found through `$ODOO_ENTERPRISE` and `$ODOO_SRC`, else `~/Workspace/{enterprise,odoo}` or
`~/src/...`. When `drift_check.py` reports missing names, or a guide's "Verified on" line is older than the
branch you work on, follow `RELEARN.md` for that guide before trusting it.

## How to use a guide on a task

1. Bug: read the guide's flow and traps, then reproduce as the right persona (trap 2) and company (trap 1).
   Look in `test_flows.py --grep <word>` for an existing test of the flow: extend it rather than starting
   from nothing.
2. Change: walk the guide's "If you touch ... also check" list, and run the tests it names.
3. Review: ask the guide's questions of the diff, plus the cross-cutting traps.
4. Forward-port or backport: read the guide's "Versions" section first.
