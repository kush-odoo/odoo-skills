# Project enterprise and its bridges

Verified on: enterprise master, 2026-12-22. Community base: `project`, `sale_project`, `hr_timesheet`.

## Mental model

- `project_enterprise` turns tasks into a schedule:
  - planned dates (`planned_date_begin` with the deadline as end);
  - `allocated_hours` computed from the assignees' working time in that range;
  - a task gantt (by user, project or partner);
  - dependencies with buffers;
  - conflict (`planning_overlap`) and dependency warnings;
  - **smart scheduling**, which plans unscheduled tasks into free time (`schedule_tasks`, `_scheduling`),
    with undo.
- Which calendar plans a task:
  - an explicit calendar;
  - else the single assignee's own non-flexible calendar, in the project's company;
  - else the project company's calendar.

  Several assignees or none means the company calendar. Without a project, the company is the active one
  (`self.env.company`): trap 1 of `SKILL.md`.
- Timezone for scheduling: the context's, then the assignee's, then the company's.
- Bridges add one concern each:
  - `project_holidays`: time-off warnings (`leave_warning`, `is_absent`), never moves dates;
  - `project_account_budget`: budget items on the project;
  - `project_account_asset`: assets;
  - `project_hr_payroll_account`: payroll contracts;
  - `project_mrp_workorder_account`: workorder costs into the analytic account;
  - `project_sale_subscription`: recurring tasks driven by the subscription;
  - `sale_renting_project`: rental orders on the project;
  - `website_appointment_sale_project`: a booked appointment creates the task with its date, people and
    hours;
  - `project_helpdesk`: converts tasks and tickets both ways;
  - `project_enterprise_hr_todo`: the todo bridge.

## Flows

| Flow | Entry points |
| --- | --- |
| Plan, move, resize a task in the gantt | `web_gantt_write`, `plan_task_in_calendar`, (**20.2+:** `_gantt_schedule_event`, the side-panel drop), `_calculate_planned_dates`, `_compute_allocated_hours` |
| Reschedule with dependencies (forward/backward, keep buffers) | `_web_gantt_get_valid_intervals`, `_web_gantt_move_candidates`, `_get_new_dates` |
| Smart schedule, undo | `schedule_tasks`, `_scheduling`, (**20.2+:** `gantt_action_undo` → `_gantt_undo_auto_scheduling`); `action_unschedule_task` |
| Warnings | `_compute_dependency_warning`, `_fetch_planning_overlap`, `_compute_leave_warning` (`project_holidays`) |
| Gantt data and unavailabilities | `get_gantt_data`, `_gantt_unavailability` (leaves, flexible employees) |
| Recurring tasks from a subscription | `_timesheet_create_task` override in `project_sale_subscription`; recurrence closed or cancelled with the subscription |
| Appointment to task | `_timesheet_create_task_prepare_values` and `_timesheet_create_task` in `website_appointment_sale_project` |
| Budget panel | `_get_budget_items`, `_compute_budget` (`project_account_budget`) |

## Invariants

- Rescheduling never plans a task in the past when going backward
  (`project2_reschedule_cascading_backward_no_planning_in_the_past`), keeps the buffers between dependent
  tasks, and does not block unrelated siblings.
- `allocated_hours` follows the working time of the assignees in the planned range: leaves and public
  holidays excluded; zero when the calendars share no hours.
- Undo of smart scheduling restores the previous dates.
- Duplicating a task does not copy its planned start.

## Traps

1. **Gantt** (most fixes): scales and precision, empty schedules, tasks without assignee, several assignees,
   progress bars for users vs portal.
2. **Calendars and leaves**: flexible employees (no unavailability), half-day and multiple leaves, multi-company time-off
   warnings, two employees of one user.
3. **Timezones**: planned dates shown and computed in different timezones; all-day cells in the gantt.
4. **Templates and roles**: projects created from templates with roles and company calendars.
5. **Budget**: expense vs revenue items, revised budgets excluded, plans mismatch.

## If you touch ... also check

- **Planned dates or allocated hours**: `project_enterprise_hr` (overrides scheduling with employee
  calendars), `project_holidays`, `timesheet_grid` (planned vs worked hours), `sale_project` remaining
  hours, the gantt JS and its HOOT tests.
- **Task creation from sale lines**: `project_sale_subscription`, `website_appointment_sale_project`,
  `sale_renting_project`, community `sale_project` (`_timesheet_create_task`).
- **Task <-> ticket**: `project_helpdesk`, `helpdesk_sale_timesheet` (keeps the sale line).

## Tests

- Bases: `TestProjectCommon` (community), `ProjectEnterpriseGanttRescheduleCommon`,
  `TestSmartScheduleCommon`.
- Run: `--test-tags /project_enterprise,/project_holidays` plus touched bridges, and `/project,/sale_project`
  when the change reaches community.
- Tours: community `project_test_tour`, patched by `project_enterprise` and `timesheet_grid` for gantt steps.
- Find a flow's test: `test_flows.py project --grep <reschedul|smart|overlap|leave|budget|recurr>`.
