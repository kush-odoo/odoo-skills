# Planning

Verified on: enterprise master, 2026-12-22 (also matches 20.0, where planning_hr_skills is still a module of its own).

## Mental model

- A **shift** is a `planning.slot`: a time range (`start_datetime`, `end_datetime`, UTC) given to zero or more
  **resources** (`resource_ids`). A resource is human (`resource_type` `user`, linked to an employee) or
  **material** (a machine, a van). No human resource means an **open shift** anyone allowed can take.
- `allocated_hours` and `allocated_percentage` compute each other on purpose: change one and the other
  follows. Hours come from the resource's working time inside the range (see "Working time").
- A shift is `draft` until **published**. Publishing sends it (mail, WhatsApp) and creates a
  `planning.planning` record: the schedule that was sent, with its own access tokens and ICS links.
- **Templates** (`planning.slot.template`) give start time, duration and role. **Recurrence**
  (`planning.recurrency`) generates the next shifts by cron, up to a horizon, and stops at the end of the
  employee's contract.
- **Roles** (`planning.role`) match shifts to resources (`default_role_id`, `role_ids` on the resource).
- Who does what:
  - planning manager: everything;
  - planning user: sees shifts, takes open shifts, unassigns or switches their own when allowed;
  - "light" user: an employee with shifts but no planning group, sees their own planning;
  - portal and public: only through tokens (ICS, the sent planning page).

## Working time (where most planning bugs live)

- Hours of a shift come from the resource's work intervals, minus time off, inside the shift range, in the
  resource's timezone. Entry points: `_get_planning_work_intervals` and `_get_planning_valid_work_intervals`
  on `resource.resource`, and `_get_duration_over_period` and `_calculate_slot_duration` on the slot.
- Four kinds of resources, and each one is a separate test case:
  - **regular calendar**: hours are the attendances inside the range;
  - **flexible hours**: works its daily or weekly hours at any time; out-of-hours only checks the day;
  - **fully flexible** (no calendar): `_is_fully_flexible`; no unavailability, no out-of-hours warning;
  - **duration-based calendar**: N hours per day at any hour of the day
    (`_filter_planning_duration_based`, `_expand_planning_duration_based_days`).
- Contracts (`hr.version`) bound the period a resource works: shifts, recurrence and copy stop at the
  contract end (tests: `recurrence_fixed_contract`, `employee_contract_validity_per_period`).
- Timezone order for the slot (`_get_tz`): user, employee, resource, context, company, UTC. New-shift
  defaults use the user's tz; durations use the resource's tz; mails and the printed planning use the
  employee's.

## Flows (user steps, then where the code starts)

| Flow | Entry points |
| --- | --- |
| Create or edit a shift, pick template or role | form/gantt, `_compute_datetime`, `_compute_role_id`, `_compute_allocated_hours` |
| Repeat a shift | `repeat` fields on the slot -> `_inverse_repeat` -> `planning.recurrency` (`_cron_schedule_next`, `_repeat_slot`) |
| Copy previous week, undo | `action_copy_previous_week`, `_copy_slots`, `action_rollback_copy_previous_week` |
| Publish and send / send / unpublish | `action_planning_publish_and_send`, `action_send` (wizard `planning.send`), `action_unpublish`, `_send_planning`, `_send_slot`, `_send_shift_assigned`; **20.2+:** the form's Send is "Resend Schedule" and refuses a draft |
| Take, unassign, switch a shift (employee) | `action_self_assign`, `action_self_unassign`, `action_switch_shift`, `action_cancel_switch`; routes in `controllers/main.py` |
| Auto plan open shifts, undo | `auto_plan_id`, `auto_plan_ids`, `_prepare_auto_plan_data`, `_auto_plan_assign_resource`, `action_rollback_auto_plan_ids` |
| Assign from the gantt, split a shift, undo | `assign_slot`, `undo_assign_slot`, `split_pill`, `undo_split_shift` |
| Schedule from the side panel | `action_plan_shift` (tests `planning_schedule_shift_from_side_panel_*`); **20.2+:** undone with `gantt_action_undo`; `_gantt_undo_methods` lists what can be undone |
| Gantt data, unavailabilities, progress bar | `get_gantt_data`, `_gantt_unavailability`, `_gantt_progress_bar` |
| Conflicts and out-of-hours warnings | `_compute_overlap_slot_count`; **20.1+:** `_compute_is_out_of_working_hours` |
| Dashboard cards | **20.1+:** `get_planning_dashboard_data` |
| Print, ICS | `planning.slot` report, `/slot/<token>.ics`, `/planning/<token>/<token>.ics` |

Sale side (`sale_planning`): confirming a sale order with a plannable service creates one **unscheduled**
shift per order line carrying the hours left to plan (`_planning_slot_generation`, `_planning_slot_values`).
Planning it splits those hours into real shifts; the remaining hours follow
(`_init_remaining_hours_to_plan`, `_update_remaining_hours_to_plan_and_values`). Auto plan for sold shifts
picks employees in priority order (`_get_employee_to_assign_priority_list`): previous shift of the same
line, closest shift of the same order, the role's default employees, then any employee with the role.

Bridges that change the flows:
- `sale_project_forecast`: shifts get a project and task from the order line.
- `project_timesheet_forecast_sale`: timesheets count as planned hours.
- `planning_sale_subscription`: the recurrence follows the subscription.
- `sale_renting_planning`: rental orders book material resources.
- `pos_sale_planning`: POS orders book shifts.
- `planning_attendance`: published shifts become the expected attendance.
- `whatsapp_planning`: sending goes through WhatsApp as well as mail.

## Invariants

- The sum of a sold line's shifts plus its unscheduled remainder equals the hours sold, before and after
  plan, split, undo and copy.
- Undo restores exactly what was there: copy previous week, auto plan (allocated hours too) and split.
- Recurrence is idempotent: running the cron twice creates no duplicates (`repeat_until_cron_idempotent`).
- Copy previous week copies a shift once, unless it was undone (`duplication_should_only_copy_once_except_if_undone`).
- An open shift created by recurrence stays draft (`recurrent_open_shifts_remain_draft`).
- Copy keeps the local wall-clock time across DST (`duplication_should_preserve_local_time`).

## Traps (each one has fix commits behind it)

1. **Without HR rights.** Publish, send, the send wizard, reassign mails, auto plan, the gantt progress bar,
   the print title, copy previous week with leaves and self-assign each needed a fix so a planning user
   without HR rights can run them. Read `employee_public_ids` / `hr.employee.public`; each such action has a
   `*_without_hr_rights` test in `planning/tests/test_user_access.py` or `whatsapp_planning`: add yours there.
2. **Flexible and duration-based in hours, auto plan and progress bar.** The fixes include extra flexible
   hours when timezones differ, duration-based days worked at any hour, allocated durations over 24 hours,
   and progress bar capacity for fully flexible employees. Run the `flexible`, `duration_based` and
   `fully_flexible` tests.
3. **Timezones.** Night shifts, 24/7 calendars (the extra minute), new-shift defaults in the day view,
   recurrence at DST, company working hours in the company tz.
4. **Open shifts and materials.** Materials are not employees: filters, conflicts, roles and publication
   warnings treat them apart. Assigned materials follow a human when they self-assign or unassign. Archiving
   a non-material resource turns its shifts into open shifts.
5. **Sending.** Employees without email or phone; one shift with several resources; a published shift sent
   to nobody (must warn); the language and tz of the employee's partner; reassign mail wording.
6. **Auto plan.** Shifts in the past, the last day of the month, breaks, rights, and the employee's company
   (sale_planning's priority searches must stay in the order's company).
7. **Multi-company.** Recurring shift company, template company domain, self-assign across companies,
   `hr.employee.public` of another company.
8. **Self-service routes vs model actions.** The routes in `controllers/main.py` and the model actions
   (`action_self_assign`, `action_self_unassign`) must apply the same checks. When you touch one, compare
   it with the other, and test both the route and the action.

## If you touch ... also check

- **Slot hours or percentage**: open shifts; recurrence; copy previous week; auto plan; gantt progress bar;
  `sale_planning`'s remaining hours; `planning_field_service` and `planning_attendance` (both read hours);
  the four kinds of resources.
- **Send or publish**: `whatsapp_planning` (`_send_slot`, `_send_shift_assigned`, `_send_planning`), the send
  wizard, mails without HR rights, open shifts, several resources.
- **Auto plan**: `sale_planning` and `sale_project_forecast` (they override the priority helpers),
  duration-based overload, rollback.
- **Assign/unassign/switch**: materials following the human, deadlines, the past, multi-company, the
  `controllers/main.py` routes.
- **Gantt server data**: `sale_planning`'s progress bar override, `planning_field_service`, HOOT tests in
  `planning/static/tests/`.

## Tests

- Bases: `TestCommonPlanning` (employees joseph, bert, janice, `planning_manager_user`, company calendar),
  `TestPlanningContractCommon` (contracts, 35h/40h calendars), `TestUiCommon` (HttpCase),
  `TestCommonSalePlanning`, `TestPlanningAttendanceCommon`.
- Run: `--test-tags /planning,/sale_planning,/whatsapp_planning,/planning_attendance`, plus every bridge
  your change reaches (`scope_map.py planning --overrides`). HOOT: `planning/static/tests/*.test.js`.
- Tours: `planning_test_tour`, `planning_shift_switching_backend`, `planning_split_shift_week`,
  `sale_planning_test_tour`; field service patches some of them.
- Find the test of a flow: `test_flows.py planning --grep <copy|recurr|auto_plan|without_hr|flexible|tz>`.

## Versions

- 19.0 and older: no field service on planning (field service is `industry_fsm` on project tasks).
- saas-19.2 to 20.0: field service moves onto shifts; several bridges arrive one by one (`scope_map.py` on the
  target branch tells which exist).
- 20.1+: planning_hr_skills is merged into `planning`; skills fields on resources live in planning.
