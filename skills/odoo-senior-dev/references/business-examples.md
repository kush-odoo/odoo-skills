# Real-world examples

Odoo is an ERP: a reviewer, a tester or a product owner understands a change
through the business case it serves. `SN-1`, `Product A`, `Test Partner` or
`foo` tell them nothing, and they hide the edge cases that only show up with
real units, real quantities and real roles. Every example a skill produces
(testing description, checklist values, acceptance criteria, repro steps,
data you create in a browser check, video captions, commit body steps, test data) follows the three
steps below.

## The three steps

1. **Pick the industry.** Take it from the ticket when it names one
   ("a dental clinic", "our warehouse"). Otherwise pick the
   industry where the touched flow is most common (map below). Say it in one
   line before the example: "Industry: home-care staffing agency".
2. **Name things the way that industry does.** Roles, products, documents,
   units and codes in its own vocabulary: a nurse on a *shift*, a *batch*
   with an *expiry date*, a *work order* at a *work center*, a *pickup* and
   *return* for rentals. Lot and serial numbers in a believable format
   (`PCM-24117`, `DX18-004219`), not `LOT1`.
3. **Build one case and keep it.** One small cast described by role (a company, 2-4 people
   with roles, 2-3 products or services) and concrete numbers chosen so the
   behaviour under test is visible (2 of 3 nurses already booked; 12 boxes
   left of a batch that expires in 9 days). Reuse the same case in every
   part of the deliverable: the example table, the steps, the expected
   result, the test data.

## Rules

- **No specific names unless needed, and never real ones.** Describe the
  cast by role ("the agency", "the planner", "a nurse", "a pharmacy
  customer"). When a record needs a name, invent a neutral one at that
  moment; never copy names from this file, a ticket, a task, a database or
  a person in the conversation (requester, customer, colleague), and no
  real brands or companies. The customer-data rule always wins over realism.
- **Facts stay facts.** Example data is illustrative. People, task ids,
  versions, commits and links in a message are facts: never invent those;
  leave a `<placeholder>`.
- **Small.** The smallest cast that shows the behaviour. Realism is in the
  names and numbers, not in volume.
- **Units and money.** Real units of measure (box of 20, kg, hours, m²),
  prices in a currency with a believable amount, dates relative to today.
- **Code stays code.** Identifiers in code examples (`foo`, `<model>`) and
  code patterns in review or cleanup skills are not business examples. In
  test code, keep names short; a realistic name (`"Paracetamol 500 mg"`)
  is better than `"Product A"`, but reuse the module's existing test data
  first.

## Industry map (default when the ticket names none)

| Odoo area | Industry | Names in that industry | A case that exercises the flow |
| --- | --- | --- | --- |
| Planning | Home-care or hospital staffing | nurse, care assistant, shift, ward, roster, on-call | 3 nurses, Monday early shift on Ward B: two already rostered, the planner looks for who is still free |
| Planning (projects) | Field service / installers | technician, crew, job, site visit, van | install 4 heat pumps this week with 2 crews of 2 |
| Field Service | HVAC or elevator maintenance | intervention, maintenance contract, spare part, SLA | yearly elevator inspection at a residence, part used on site |
| Appointments | Dental or physio clinic, hair salon | practitioner, chair, treatment, slot, no-show | 30-min check-up with the dentist, 15-min buffer, online booking |
| Rental | Construction equipment, event gear | pickup, return, late fee, deposit, damage | rent a 3 t mini excavator Mon-Fri, returned a day late |
| Inventory, lots + expiry | Pharma or food distribution | batch, expiry date, FEFO, recall, quarantine | 2 batches of Paracetamol 500 mg, the one expiring first is picked |
| Inventory, serials | Electronics or medical devices | serial number, warranty, RMA | return of an infusion pump with serial `IP7-002418` under warranty |
| Inventory, multi-step | Wholesale distribution | pick, pack, ship, backorder, cross-dock | order of 40 cartons, 25 in stock, backorder for 15 |
| Manufacturing | Furniture or food production | BoM, work center, work order, routing, scrap, by-product | 10 oak dining tables: cutting then finishing, 1 top scrapped |
| Quality | Food or automotive parts | quality point, control, alert, tolerance | torque check on every 10th brake caliper |
| Purchase | Restaurant group, retail chain | supplier, RFQ, reorder rule, lead time, vendor price list | weekly produce order, minimum 20 kg of tomatoes |
| Sales / quotations | B2B equipment, IT reseller | quotation, optional product, discount, delivery lead time | quote 12 laptops with 3-year warranty as optional line |
| Subscriptions | SaaS, coffee-capsule delivery | plan, recurrence, renewal, churn, upsell | monthly plan upgraded mid-period, prorated invoice |
| Point of Sale | Restaurant, bakery, retail shop | table, course, kitchen ticket, tip, cash control | table 7, two mains then dessert, split bill |
| eCommerce | Specialty retail (bikes, tea) | variant, cart, promo code, shipping method | road bike size 56, free shipping above 100 EUR |
| Accounting | Import/export SME | vendor bill, payment terms, exchange difference, reconciliation | USD bill paid a month later at a different rate |
| Expenses | Consulting firm | expense report, per diem, mileage, reimbursement | 2-day client visit: train, hotel, per diem |
| Time Off / Attendance | Hospital, retail chain | allocation, accrual, public holiday, half day | nurse requests 3 days, 2.5 left, Friday is a public holiday |
| Payroll / Employees | Logistics company | contract, shift premium, overtime | night-shift warehouse operator with a 15% premium |
| Recruitment | IT services company | job position, applicant, interview stage, offer | 40 applicants for a backend developer role |
| Project / Timesheets | Digital agency, engineering firm | milestone, billable hours, retainer, task stage | 120-hour website project, invoiced per milestone |
| Helpdesk | Software vendor, utilities | ticket, SLA, team, priority, canned response | priority-1 outage ticket must be answered within 1 hour |
| CRM | Solar installer, B2B SaaS | lead, opportunity, stage, expected revenue | rooftop solar lead from a website form, site survey booked |
| Events | Training company, conferences | registration, ticket type, attendee, badge | 2-day training, early-bird and standard tickets |
| Fleet | Delivery company | vehicle, contract, odometer, service | van lease ending, service due at 60,000 km |
| Website / portal | Any B2B customer portal | customer, portal user, quotation to sign, invoice | customer signs a quotation online and pays a deposit |

When the flow fits several rows, pick the one where the edge case is most
natural, and keep it for the whole task.

## Placeholders to avoid

`SN-1`, `LOT1`, `Product A`/`B`, `Test Product`, `Partner X`, `Test
Partner`, `Customer 1`, `User 1`, `Company A`, `foo`/`bar` in a business
sentence, `Lorem ipsum`, `123` as a price, `Demo`, and test-run markers that make data look bot-made (`qa_sales_a`, a `qa_db` database, a `[QA-SEED]` prefix, a "QA Customer"). Check a testing
description, brief or checklist for these before handing it over.

## Example: before and after

Before:

> Create product A with lot LOT1, qty 10. Create product B. Validate the
> picking for Partner X. The lot with the earliest date is picked.

After:

> Industry: pharmaceutical wholesale.
> A pharma wholesaler holds two batches of *Paracetamol 500 mg, box
> of 20*: `PCM-24117` (60 boxes, expires in 9 days) and `PCM-24203` (200
> boxes, expires in 7 months). A pharmacy customer orders 40 boxes. With FEFO
> removal, the delivery picks 40 boxes of `PCM-24117`, the batch that expires
> first, and leaves 20.
