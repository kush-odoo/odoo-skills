# Helpdesk

Verified on: enterprise master, 2026-12-22 (module list also valid for 20.0).
Timesheet bridges (`helpdesk_timesheet`, `helpdesk_sale_timesheet`) are in `timesheet.md`; field service
interventions from tickets in `field-service.md`.

## Mental model

- A **ticket** (`helpdesk.ticket`) belongs to a **team** (`helpdesk.team`). The team holds nearly all
  behaviour:
  - stages;
  - visibility (`privacy_visibility`: invited internal, all internal, portal);
  - assignment (`auto_assignment`, `assign_method`: randomly, balanced, tags);
  - working calendar (`resource_calendar_id`);
  - SLA switch (`use_sla`);
  - auto-close;
  - mail alias;
  - which website, livechat, forum, slides and knowledge features are on.
- A ticket's company is its team's company (`company_id` related, stored). The customer may belong to
  another company or none.
- **SLA policies** (`helpdesk.sla`) match tickets by team, priority, tags, customer, and products when
  `helpdesk_sale_timesheet` is installed. They create one **SLA status** (`helpdesk.sla.status`) per matching
  policy on the ticket, each with a **deadline** computed in the team's working calendar. Reaching the
  target stage marks it reached. Some stages are excluded and freeze the clock (the customer is "waiting").
- Folded stages are closing stages: entering one sets `close_date`, leaving one clears it. Rating and stage
  mails come from the stage (`template_id`, `rating_template_id`).
- Customers reach tickets through the portal (`/my/tickets`, token links) and, with `website_helpdesk`,
  through the team's web form, knowledge base, forum and slides.

## Flows

| Flow | Entry points |
| --- | --- |
| Ticket from email | team mail alias -> `message_new` on the ticket; customer matched or created; CC become followers |
| Ticket from website form / livechat / lead | `website_helpdesk` form (sudo create), `website_helpdesk_livechat` chatbot, `crm_helpdesk` lead conversion |
| Assign | `_compute_user_and_stage_ids` -> `_determine_user_to_assign` (randomly, balanced on open tickets, tags); members on time off skipped via `_get_working_users_per_first_working_day` (`helpdesk_holidays`) |
| SLA | `_sla_apply`, `_sla_find`, `_sla_generate_status_values`, deadlines in `helpdesk.sla.status` `_compute_deadline`; reached in `_sla_reach` on stage write; ticket `sla_deadline`, `sla_reached`, `sla_reached_late`, `sla_fail` |
| Stage change, close, rate | `write` on the ticket (close_date), stage templates, `_send_ticket_rating_mail`; customer closes from portal (`/my/ticket/close/...`) |
| Auto-close inactive tickets | cron -> `_cron_auto_close_tickets` (reminder first, only from the team's chosen stages) |
| After-sales | refund: `account.move.reversal` from the ticket (`helpdesk_account`); return: `stock.return.picking.helpdesk` (`helpdesk_stock`); replacement `action_create_replacement`; repair `action_repair_order_form` (`helpdesk_repair`); coupon or gift card wizards (`helpdesk_sale_loyalty`) |
| Convert ticket <-> task | `action_convert_to_task`, `action_convert_to_ticket` (`project_helpdesk`; sale line kept with `helpdesk_sale_timesheet`); **20.2+:** unvalidated timesheets move along if the target project, or the team's, has timesheets on (`_convert_tickets_to_tasks`, `_convert_tasks_to_tickets`) |
| Reports | ticket analysis and SLA analysis reports (hours open, success rate) |

## Invariants

- `close_date` is set if and only if the stage is folded (also for a ticket created in a closed stage).
- An SLA status is reached at most once and keeps its reached date when the ticket moves team or stage
  later (`sla_reached_kept_after_transfer`).
- Deadlines count only working time of the team's calendar, minus leaves; time in excluded stages does not
  count.
- Assignment never picks a user who cannot see the team's tickets, nor one on time off that day.
- A portal customer sees only tickets they are allowed to (own, their company's when allowed, shared).

## Traps (each has fix commits behind it)

1. **Calendar and company.**
   - The SLA clock and the duration fields use the team's calendar. The team's default calendar is the
     active company's, not the team's company's: a known source of AccessErrors when a user of another
     company opens the ticket.
   - Without a calendar, the SLA code must not crash
     (`move_ticket_to_done_and_cancel_with_disabled_sla_and_no_calendar`).
2. **SLA edge cases.**
   - A target stage removed from the team, or skipped by a jump to a later stage.
   - Excluded stages left behind after the team changes.
   - Tags added or removed after creation.
   - Product and partner policies together (`sla_on_ticket_both`).
   - Analysis report filters on reached or failed.
3. **Visibility and access.**
   - Invited-internal teams: users who follow the team or a ticket.
   - Internal users reaching a ticket through a message partner.
   - Portal users and their company's tickets.
   - Write access needed to subscribe to a team.
   - `ir.rule` for `helpdesk.team` was misconfigured once. Test every visibility as the persona, never as admin.
4. **Mail gateway.**
   - Multi-company aliases.
   - The customer's email must not be overwritten on ticket creation.
   - Forwarded content kept in the description.
   - Mail scanners clicking links must not close or rate tickets (`ignore_mail_scanner_closure`).
5. **Assignment with time off.** Time-off lookup needs sudo for users without HR rights; portal-created
   tickets must still auto-assign; global leaves and the resource calendar matter.
6. **Website.**
   - The form creates with sudo: check what a public user can set.
   - Duplicate ticket check.
   - Team on several websites, translations of the form, the menu when a team is archived.

## If you touch ... also check

- **SLA computation**: `helpdesk_sale_timesheet` (product SLAs, `_sla_status_fix_for_sale_line`), the SLA
  analysis report, the dashboard, the deadlines-during-work and after-work tests, a team without calendar.
- **Assignment**: `helpdesk_holidays` (time off), tags method across several teams, portal and mail
  creation, multi-company resources.
- **Ticket `write` or `create`**: `helpdesk_sms` and `website_helpdesk_livechat` override both; stage mails;
  close dates; SLA reach.
- **Team create or write**: `website_helpdesk` and `website_helpdesk_livechat` override them (website menu,
  livechat channel); the alias.
- **Portal routes**: token access, the customer close route (sudo write after the check), portal share.
- **After-sales wizards**: the sale order of the ticket (`helpdesk_sale`), multi-step delivery returns,
  credit notes from several invoices, the ticket counters.

## Tests

- Base: `HelpdeskCommon` (`helpdesk/tests/common.py`), used by most bridges; SLA tests in
  `test_helpdesk_sla.py`; portal in `test_helpdesk_portal.py`; ratings in `test_helpdesk_rating.py`.
- Run: `--test-tags /helpdesk,/helpdesk_holidays,/website_helpdesk` plus the bridges your change reaches
  (`scope_map.py helpdesk --overrides`).
- Tours: `helpdesk_tour` (**20.1+:** no test runs it, walk it by hand), `helpdesk_search_ticket_on_portal_tour`, (**20.1+:** `website_helpdesk_duplicate_ticket_tour`),
  livechat chatbot tours.
- Find a flow's test: `test_flows.py helpdesk --grep <sla|assign|portal|visibility|close|rating|mail>`.

## Versions

- Security on master is `security/ir.access.csv`; older branches use `ir.model.access.csv` plus `ir.rule` records.
- Run `scope_map.py helpdesk` on the target branch: some channel modules (forum, knowledge, slides forum)
  differ between versions.
