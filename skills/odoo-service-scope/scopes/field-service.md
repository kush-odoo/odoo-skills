# Field Service (on planning shifts)

Verified on: enterprise master, 2026-12-22; 20.0 has the same modules
(**20.1+:** also `planning_field_service_product`). Read `planning.md` first: an intervention is a shift, so
every planning trap applies here too.

## Mental model

- An **intervention** is a `planning.slot` with a customer (`partner_id`), seen by users of the field
  service groups (`planning.group_field_service_*`). There is no "is field service" flag: the customer,
  the groups and the extra states make it one.
- States add `3_in_progress` and `4_completed` to `draft` and `published`. The technician signs in
  (`action_sign_in`: start now, state in progress, assign themselves if nobody is, share their location),
  then completes (`action_complete` / `_action_complete`).
- Completing triggers the rest, through bridges:
  - timesheets and sale order lines for time, travel and materials (`planning_field_service_sale_timesheet`);
  - the delivery of materials (`planning_field_service_sale_stock`);
  - the worksheet (`planning_field_service_worksheet`);
  - the customer's signature and the intervention report (portal);
  - the rating request.
- **Equipment** (`lot_ids`): the customer's serial or lot numbers, maintained by a running subscription
  contract (`planning_field_service_stock_subscription`), with delivery dates. **Warranty**
  (`under_warranty`) zeroes the price of the service lines; with a running contract it is computed from
  the subscription.
- **Travel**: time and distance in and out, from Mapbox isochrones when a token is set, else a haversine
  estimate. Auto plan uses travel and the technician's locations: the company address, their work
  location, today's other interventions, open-shift customers.
- Map views: a static map, a live map with technicians' positions (`update_resource_live_location`;
  outdated positions are removed by cron) and a map timeline.

## Flows

| Flow | Entry points |
| --- | --- |
| Create from a sale order, a ticket or the gantt | `sale_planning` generation; `helpdesk_planning_field_service` `action_plan_intervention`; gantt/calendar |
| Confirmation mail to the customer on publish | company template, sent once, only for published shifts (`confirmation_email_*` tests) |
| Sign in, break, complete | `action_sign_in`, break time onchange, `action_complete`, `_action_complete` (overridden by the sale and stock bridges) |
| Report, signature, send | `action_sign_report`, portal `/my/field-service/<id>` and its sign route, `action_send_report`, `intervention_report` (`worksheet_custom`) |
| Materials and delivery | product catalog on the shift, `_prepare_materials_delivery`, `_validate_stock`, delivery date per lot |
| Billing | `_generate_timesheets`, `_generate_service_sale_order_lines`, travel fee and fixed fee products, customer pricelist |
| Equipment and contracts | `_compute_lot_ids`, lots added from materials, contracts that maintain a lot |
| Auto plan with travel | planning auto plan + travel estimates, gaps around breaks, rollback to the original window |
| Ticket to intervention | `helpdesk_planning_field_service` (`_get_intervention_action`, `action_view_interventions`) |

## Invariants

- Completing twice does not bill or deliver twice; generated timesheets and lines are tied to the shift.
- Warranty: lines of a warranty intervention cost 0, and stop being 0 when warranty is removed.
- Lots added from materials join the customer's equipment without erasing it, and leave with the material.
- Delivery date of a lot: the latest delivery wins; a full return clears it, a partial return keeps it.
- The customer's messages do not go to assigned technicians as followers; publishing subscribes each
  resource only to their own shift.

## Traps (each has fix commits behind it)

1. **Rights**: technicians often lack sales, inventory or HR rights. They must still sign in (also on a shift with
   several employees), complete with a travel fee, open their timesheets and read the report
   (`*_without_hr_rights`, `read_without_sales_nor_inventory_rights`).
2. **Route, map and geolocation**: missing technician or customer location, denied browser geolocation,
   Mapbox failures and the fallback, rounding of distance.
3. **SOL and billing**: the order of the shift (`_compute_sale_order_id`), shipping address as the shift
   address, pricelists, travel and fixed fees, warranty prices.
4. **Equipment and warranty**: the customer's lots versus a contract's, `_compute_lot_ids` resetting a hand-picked
   subset, completed shifts rewritten by contract changes.
5. **Reports**: the report is refused when nothing is in it (`_is_intervention_report_available` is
   extended by the timesheet and worksheet bridges); portal access to the report by token.
6. **Planning traps** apply as-is: timezones, flexible resources, sending without HR rights.

## If you touch ... also check

- **`_action_complete`**: `planning_field_service_sale_timesheet` (timesheets, SOLs, travel) and
  `planning_field_service_sale_stock` (delivery, lock); the rating mail; the report availability.
- **Equipment or warranty**: `planning_field_service_stock`, `_sale_stock`, `_stock_subscription`, the
  stock tracking wizard, completed shifts.
- **Sale line or partner of a shift**: `sale_planning`, the shipping address, the helpdesk ticket's partner.
- **Report templates**: every bridge that inherits `worksheet_custom_page` (sale timesheet, stock, worksheet,
  `l10n_din5008_planning_field_service`).
- **Auto plan**: travel estimates, breaks, rollback of published shifts, the planning auto plan tests.

## Tests

- Bases: `TestPlanningFieldServiceCommon`, `TestPlanningFieldServiceSaleTimesheetCommon`,
  `TestProjectTimesheetForecastFieldServiceSaleCommon`; helpdesk combines `HelpdeskCommon` with the first.
- Run: `--test-tags /planning_field_service,/planning_field_service_sale_timesheet,/planning_field_service_stock,/planning_field_service_sale_stock`
  and the other bridges the change reaches (`scope_map.py field-service --overrides`), plus `/planning`.
- Tours: `planning_field_service_tour`, onboarding tour; planning's shift switching tour is patched here.
- Find a flow's test: `test_flows.py field-service --grep <sign_in|warranty|lot|delivery|travel|report|confirmation>`.

## Versions

- 19.0 and older: field service is `industry_fsm` on project tasks, so a fix there does not port mechanically.
- saas-19.2 to 20.0: the bridges arrive one by one (stock subscription, barcodes, stock); check which exist
  on the target branch with `scope_map.py field-service`.
