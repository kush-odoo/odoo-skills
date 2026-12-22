# Timesheets (grid, validation, timer, Assistant, billing) and the helpdesk timesheet bridges

Verified on: enterprise master, 2026-12-22. Community base: `hr_timesheet`, `sale_timesheet`, `sale_project`.

## Mental model

- A timesheet is an `account.analytic.line` with an employee and a project (and maybe a task, a ticket, a
  sale order line). Enterprise adds four layers on top of the community model:
  - **grid encoding** (`timesheet_grid`, view built on `web_grid`);
  - **validation**: approvers lock lines, and `last_validated_timesheet_date` on the employee locks
    everything before it;
  - **timer and systray**: start, stop and round time;
  - the **Timesheet Assistant**: it reads ActivityWatch and calendar events, matches them with rules
    (`aw.rule`) and proposes timesheets.
- Billing (`sale_timesheet_enterprise`):
  - lines are billable or not (`is_billable`), linked to a sale order line (`so_line`);
  - a company setting picks whether all timesheets or only approved ones are invoiced
    (`sale.invoiced_timesheet`);
  - employees have a billable time target, a billing rate and a leaderboard.
- Encoding unit: hours or days per company (`timesheet_encode_uom_id`); days convert through the employee's
  hours per day.

## Flows

| Flow | Entry points |
| --- | --- |
| Encode in the grid | `grid_update_cell` (creates or adjusts a line for the cell), `grid_unavailability` (leaves, public holidays, schedule) |
| Timer and systray | `action_timer_start`/`stop` (`timer.mixin` in `timer`), rounding `action_round_timesheet_time` with `timesheet_grid.timesheet_min_duration` / `timesheet_grid.timesheet_rounding`; systray prefill (`_get_timesheet_systray_pre_filled_form_fields`); `timesheet_grid_hr_attendance` starts from the attendance check-in |
| Validate / invalidate | `action_validate_timesheet`, `action_invalidate_timesheet`, `_compute_can_validate`; locks `_check_can_write`, `check_if_allowed` |
| Reminders | crons on `res.company`: `_cron_timesheet_reminder_employee`, `_cron_timesheet_reminder` |
| Merge | `hr_timesheet.merge.wizard`, `_get_timesheets_to_merge` (blocked on validated lines) |
| Assistant | `aw.rule` (regex rules per app), `_get_assistant_odoo_models`, `_get_aw_timesheet_fields_specification`, calendar events (`timesheet_grid_calendar`, `_get_assistant_events_getters`), helpdesk tickets (`helpdesk_timesheet`) |
| Billing | `_compute_so_line`, `_get_invoiced_timesheet_domain`, `get_kpi_data` (**20.2+:** shown by a banner view, `get_timesheet_banner_data`), `_get_leaderboard_data`; delivered quantity on the order line (`_timesheet_compute_delivered_quantity_domain`) |
| Tickets | `helpdesk_ticket_id` on the line (`helpdesk_timesheet`): project, analytic account and company follow the ticket; `helpdesk_sale_timesheet` gives the ticket a sale order line (`_compute_sale_line_id`) that its timesheets bill on |

## Invariants

- A validated line cannot be changed or deleted by a non-approver; nothing on or before the employee's
  `last_validated_timesheet_date` can be edited by them.
- An approver validates their team's lines, not their own; managers validate all. **20.2+:** the approver's
  backups can too, if they have the approver group.
- With "approved only" invoicing, unvalidated lines are never invoiced; an invoiced line keeps its order line.
- Rounding: apply the minimum duration first, then round up to the step.
- A line's project, task, ticket and company stay consistent: moving the task or ticket moves the line, or
  is refused.

## Traps (each has fix commits behind it)

1. **Assistant** (most of the master fixes): rule regexes per app, AFK and small events, overlaps, learning
   that must only use relevant lines, prefill with archived or deleted tasks, other companies' records. The
   rules clear their project or task when it moves to another company (`project_moved_to_another_company_cleared`).
2. **Timer**: the user's timezone and UTC midnight (`systray_timer_survives_utc_midnight`), multi-company
   systray, archived projects, the inline form state, rapid double saves.
3. **Unavailabilities and overtime**: leaves and public holidays of the employee's company only
   (`grid_unavailability_does_not_include_other_company_leaves`), flexible employees (no expected hours),
   schedule changes, users who are employees in several companies.
4. **Access**: employee vs approver vs manager, private projects reached through a helpdesk team, the
   portal timesheet domain (`_timesheet_get_portal_domain`), project sharing.
5. **Billing**: the SOL computed from task, ticket or project; changing the customer after invoicing; the
   billable checkbox only when it has an effect; remaining hours on the order line.
6. **Company and UoM**: days vs hours must come from the record's company, not `self.env.company`
   (trap 1 of `SKILL.md`).

## If you touch ... also check

- **`_compute_so_line` or the SOL of a line**: `helpdesk_sale_timesheet`, `planning_field_service_sale_timesheet`,
  `sale_subscription_timesheet`, `project_timesheet_forecast_sale` (planned hours); invoicing policy all vs approved.
- **Validation or locks**: merge wizard, grid edits, `sale_timesheet_enterprise`'s invalidate override, the
  portal and project sharing.
- **Grid server methods**: `web_grid` JS model, `sale_timesheet_enterprise`'s `grid_update_cell` override,
  HOOT tests in `timesheet_grid/static/tests/`.
- **Assistant models or fields**: every bridge that extends `_get_assistant_odoo_models` or
  `_get_aw_timesheet_fields_specification` (`sale_timesheet_enterprise`, `helpdesk_timesheet`,
  `timesheet_grid_calendar`, `helpdesk_timesheet_calendar`).
- **UoM**: grid widget, reminders, leaderboard targets in days.

## Tests

- Bases: `TestCommonTimesheet` (community `hr_timesheet`), `TestCommonSaleTimesheet` (`sale_timesheet`),
  `TestHelpdeskTimesheetCommon`; validation in `timesheet_grid/tests/test_timesheet.py`; Assistant in
  `test_aw_rule.py`.
- Run: `--test-tags /timesheet_grid,/sale_timesheet_enterprise,/helpdesk_timesheet,/helpdesk_sale_timesheet`,
  and `/hr_timesheet,/sale_timesheet` when the change reaches community.
- Tours: `timesheet_tour`, `timesheet_overtime_hour_encoding`, `timesheet_overtime_day_encoding`.
- Find a flow's test: `test_flows.py timesheet --grep <validat|timer|aw|unavailab|kpi|merge|uom>`.

## Versions

- The Assistant (`aw.rule`, ActivityWatch) is recent: check `scope_map.py timesheet` on the target branch
  before backporting anything that touches it.
