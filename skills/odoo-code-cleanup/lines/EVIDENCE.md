# Evidence log (not loaded at runtime)

Concrete hits seen on master while building the categories, with file:line as of
the build. Line numbers go stale: use them to re-test the scanners, not as findings.

## categories_python.md

- **PY-01**: `upgrade/migrations/hr_payroll/saas~19.4.1.0/post-migrate.py:5` `if not util.version_gte("saas~19.4"):` (dead branch in a 19.4 script); `upgrade/migrations/base/saas~19.2.1.3/pre-10-modules.py:12` `group_id and util.version_gte("saas~19.1")` (always true). 19 hits across `upgrade/migrations`, mostly very old folders.
- **PY-02**: `odoo/addons/iot_drivers/driver.py:92` "TODO: remove when v19.0 is deprecated - backward compat for db that don't handle longpolling direct response"; `odoo/addons/website_event_track/controllers/event_track.py:77` "remove in a few stable versions (v19?), including the prevent_redirect param in templates".
- **PY-03**: `enterprise/planning_field_service_sale_timesheet/models/planning_slot.py:413` `if 'crm.team' in self.env:` (`crm.team` is `_name` in `odoo/addons/sales_team/models/crm_team.py:9`, within the closure). 1 true hit among 14 checks in the corpus.
- **PY-04**: `odoo/addons/stock/wizard/product_label_layout.py:60` `uom.product_uom_unit` with `raise_if_not_found=False`, result passed straight to `_has_common_reference(uom_unit)` (the guard protects nothing). Candidate only.
- **PY-06**: `enterprise/l10n_mx_edi/models/l10n_mx_edi_document.py:962` `elif False:  # TODO PODEBI` (dead branch assigning `'05'`); `odoo/addons/mrp/models/mrp_production.py:2502` `return another_action or True` (always truthy: check callers).
- **PY-07**: `odoo/addons/snailmail/models/snailmail_letter.py:357` `return error` after an `if ... else: return ...` chain.
- **PY-08**: `odoo/addons/stock/wizard/stock_backorder_confirmation.py:50` `pickings_to_do = self.env['stock.picking']` only `|=` at :54; `odoo/addons/hr_presence/models/hr_employee.py:29` `all_employees = employees`; `enterprise/mrp_workorder/models/mrp_workorder.py:350` `processed_move` init (and `|=` to :397).
- **PY-09**: `enterprise/planning/models/planning_slot.py:2363` `new_slot_values = []` then reassigned on the next line; `enterprise/l10n_au_hr_payroll/models/hr_payslip.py:1117` `withholding = 0.0` overwritten at :1119.
- **PY-10**: `odoo/addons/mail/models/template_reset_mixin.py:96` `for rec in records:` calls `template._override_translation_term(...)` without `rec`; `enterprise/l10n_us_direct_deposit/models/res_partner_bank.py:23` `for bank in self:` writes `self.wise_bank_account`.
- **PY-11**: `enterprise/l10n_be_hr_payroll/models/hr_payslip.py:3611` `_get_sum_european_time_off_days(self, check=False)`: `check` never read, only caller (`:169`) does not pass it; `enterprise/hr_payroll/models/hr_payslip.py:249` `_schedule_period_start(..., country_code=False)` unused but `hr_payslip_run.py:338` still passes it (callers must change too).
- **PY-12**: `odoo/addons/account/models/account_move_send.py:662` `from_account_move_send=True`; `odoo/addons/website/models/html_text_processor.py:35` `html_processing=True`; `enterprise/l10n_au_hr_payroll_api/models/l10n_au_stp.py:68` `payroll_presubmit=True` (each occurs once repo-wide).
- **PY-13**: `odoo/addons/bus/websocket.py:142` `HEARTBEAT_OP = {Opcode.PING, Opcode.PONG}` (single occurrence workspace-wide); `enterprise/l10n_es_reports/models/aeat_tax_reports.py:116` `MOD_349_KEYS`.
- **PY-14**: `odoo/addons/stock_landed_costs/models/stock_landed_cost.py:145` (9-line commented loop on `standard_price`); `odoo/addons/mail/models/mail_thread.py:551` `# if track_records: ... precommit.data.pop(...)`.
- **PY-15**: `odoo/addons/hr_presence/models/res_users_log.py:3` `api` (word occurs once in file); `odoo/addons/l10n_be/models/account_move.py:9` `fields` (once).
- **PY-16**: `odoo/addons/stock/models/stock_move_line.py:77` `move_partner_id` (single occurrence repo-wide); `enterprise/databases/models/project_project.py:66` `database_api_key_to_use` marked `# unused: TODO: to remove in master`.
- **PY-18**: `enterprise/l10n_ch_hr_payroll/models/l10n_ch_ijm.py:20` `@api.depends('insurance_company')` on `_compute_insurance_code`: no field `insurance_company` exists anywhere and `insurance_code` (`:15`) has no `compute=`, so the whole method is dead too. Only hit of this kind in the corpus.
- **PY-19**: `enterprise/accountant/models/chart_template.py:7` `_post_load_data` only calls `super()._post_load_data(...)`; `enterprise/l10n_be_reports/models/account_return.py:21` `_get_start_date_elements`. Both candidates: read the class for MRO intent.
- **PY-20**: `enterprise/sign/models/sign_request.py:445` `self.env['ir.actions.act_window'].sudo().sudo().search(`; `odoo/addons/stock/models/stock_warehouse.py:908` `.mapped('lot_stock_id').mapped('location_id')` (Low, style).
- **PY-21**: `odoo/addons/stock/models/stock_move.py:1676` trailing `pass` after the `if` block; `odoo/addons/sms/wizard/sms_composer.py:380` bare `message_sms_vals` statement.
- **PY-22**: hints only: `odoo/addons/website_event_exhibitor/controllers/exhibitor.py:233` broad `except Exception: pass` around `literal_eval` of a request parameter (deliberate). No confirmed dead handler in master; this category mostly produces review questions.
- **PY-23**: `odoo/addons/hr_timesheet/models/project_task.py:297` both arms assign the same `warning_msg`; `enterprise/delivery_bpost/models/bpost_request.py:51` both arms set the same `base_url`.
- **PY-24**: `odoo/addons/account/models/account_move.py:1011` `@deprecated` `_compute_made_sequence_gap` (body `pass`) is still overridden with a `super()` call at `odoo/addons/l10n_latam_invoice_document/models/account_move.py:238`; `account_move.py:6409` `_set_next_made_sequence_gap` deprecated wrapper.
- **PY-25**: `odoo/addons/l10n_in_sale/wizard/sale_make_invoice_advance.py:10` `_prepare_invoice_values` calls `super()._prepare_invoice_values(order, so_line, accounts)`; `odoo/addons/l10n_hu_edi/models/res_partner.py:46` `_run_vies_test`; neither name is defined anywhere else in odoo/enterprise/upgrade.

Moved from the category file (false positives, framework anchors, provenance):

- **PY-02 (context)**: the category file pinned "current version 20.1" when it was built.
- **PY-03 (false positives)**: `account_edi_ubl_cii` checks `fleet.vehicle`; `l10n_ec`, `cloud_storage_migration`, `website_slides`, `base_partner_merge` checks are legitimate optional-feature probes.
- **PY-04 (false positive)**: `odoo/addons/mass_mailing/models/mailing_contact.py:315` (`raise_if_not_found=False` on a user-toggled view, intentional).
- **PY-05 (false positives)**: mixin probes `mail/models/models.py:79,192,548`, `portal_mixin.py:63,69`, `payment_custom/models/payment_transaction.py:108,110`.
- **PY-06 (false positive)**: `enterprise/web_studio/models/studio_approval.py:471` `rules_seen.add(...) or True`.
- **PY-13 (false positives)**: `payment_paypal` `DEFAULT_PAYMENT_METHOD_CODES`, `payment_stripe` `INDIAN_MANDATES_SUPPORTED_CURRENCIES` (const.py read from sibling files).
- **PY-14 (false positives)**: `hr_payroll/models/hr_payslip.py:3367,3375` example data blocks; `models.py:3242` `# rows = [(id1, ...)]`; `ir_exports.py:50`.
- **PY-15 (false positive)**: `knowledge/controllers/article_thread.py:8` `from odoo.addons.mail.controllers.thread import ThreadController` (Medium, re-export).
- **PY-18 (provenance)**: commit 65ad6e91f8 removed two stored booleans together with their `@api.depends` entries.
- **PY-19 (false positive)**: `sale_commission/report/commission_report.py:48` sets `get_views._readonly = False` after a pass-through def.
- **PY-21 (shape)**: `Procurement = Procurement` inside a function.
- **PY-22 (false positives)**: `account_tax_python/models/account_tax.py:111` (safe_eval handler, legitimate); `mrp_subcontracting/__init__.py:25` (`except Exception` in uninstall hook).
- **PY-24**: `request.cr/uid/context` deprecated since 19.0 at `odoo/odoo/http/requestlib.py:152,162,172`; `env.is_admin()/is_system()/is_superuser()` `@deprecated` since 21.0 at `odoo/odoo/orm/environments.py:172-185`; 0 callers at build time.
- **PY-26 (not dead, install-time fast paths)**: `website_sale/models/product_template.py:64`, `point_of_sale/models/product_template.py:19`, `hr_recruitment/models/hr_job.py:21`.

## categories_js.md

- **JS-01**: `odoo/addons/html_editor/static/src/fields/x2many_field/x2many_media_viewer.js:79` `async onAdd({ context, editable } = {})` (both unused, caller passes nothing relevant); `odoo/addons/html_builder/static/src/core/visibility_plugin.js:155` `isCleaning = false` never read.
- **JS-02**: `odoo/addons/web/static/src/search/utils/dates.js:107` `let plusParam;` (never assigned); `odoo/addons/point_of_sale/static/src/app/models/pos_order_line.js:105` `let unitPart = "";` (value unused).
- **JS-03**: `enterprise/hr_referral/static/src/views/kanban.js:20` `this.showGrass = referralData.show_grass || true;` (always true; line 16 already sets true, so the RPC and the `t-if` in `kanban.xml` are dead); `enterprise/appointment/static/src/views/appointment_calendar/year/appointment_calendar_year_renderer.js:173` `if (!this.isSlotCreationMode)` with `super.isSelectionAllowed?.(...) || true` inside.
- **JS-04**: `odoo/addons/pos_loyalty/static/src/app/models/pos_order_line.js:148` `super.isServiceFeeApplicable?.() ?? true` (base at `point_of_sale/static/src/app/models/pos_order_line.js:487`, `point_of_sale` is a hard dependency); `odoo/addons/website/static/src/components/dialog/seo.js:575` `this.props.description?.length` while `description: t.string()` is required (`:509`).
- **JS-05**: `odoo/addons/stock/static/src/components/stock_overview/stock_overview.js:9` `setup() { super.setup(); }`; `odoo/addons/web/static/src/views/form/form_compiler.js:175` `compileButton(el, params) { return super.compileButton(el, params); }`.
- **JS-06**: `odoo/addons/l10n_es_pos/static/src/app/services/pos_store.js:5` `_getCreateOrderContext` (base `PosStore` has no such method, no caller); `odoo/addons/website_event_track_live_quiz/static/src/interactions/quiz.js:11` `submitQuiz` calls `super.submitQuiz()` but `website_event_track_quiz` has no `submitQuiz`.
- **JS-07**: `odoo/addons/mail/static/src/core/common/message.js:133-134` `expandOptions`, `emailHeaderOpen` (declared, referenced nowhere in odoo/enterprise); `odoo/addons/mail/static/src/core/common/thread.js:99` `isReplyingTo`.
- **JS-08**: `odoo/addons/mail/static/src/discuss/core/common/action_panel.js:26` `contentPadding` (name appears only in its declaration); `odoo/addons/point_of_sale/static/src/app/components/orderline/orderline.js:13` `showTaxGroupLabels`.
- **JS-09**: `odoo/addons/account/static/src/components/stock_valuation/stock_valuation_report.xml:76,87` `displayDebitCredit="true"` passed to `StockValuationReportLine` (`stock_valuation/line/line.js:6-14` has no such key; no other reference repo-wide).
- **JS-10**: `odoo/addons/point_of_sale/static/src/app/screens/payment_screen/payment_screen.js:34` and `.../ticket_screen/invoice_button/invoice_button.js:20` `this.invoiceService = useService("account_move")` never used.
- **JS-11**: `odoo/addons/calendar/static/src/views/attendee_calendar/attendee_calendar_controller.xml:24` `... : this.onRetryMicrosoftSync` (defined nowhere); `odoo/addons/html_editor/static/src/components/history_dialog/history_dialog.xml:4` `t-on-after-render="this._onAfterRender"`; `odoo/addons/hr/static/src/components/department_chart/department_chart.xml:33` `this.hideTree` is a local `t-set`.
- **JS-12**: `odoo/addons/point_of_sale/static/src/app/screens/ticket_screen/ticket_screen.xml:192` `t-set="toRefundDetail"` never used; orphan candidate `enterprise/hr_payroll/static/src/components/warning_color_badge/warning_color_badge.xml:3` `hr_payroll.WarningColorBadge`.
- **JS-13**: `odoo/addons/account/static/src/components/bill_guide/bill_guide.js:12` `DocumentFileUploader` (xml renders only `AccountFileUploader`); `odoo/addons/mail/static/src/core/common/create_poll_dialog.js:12` `EmojiPicker`; `odoo/addons/point_of_sale/static/src/app/components/navbar/navbar.js:25` `SaleDetailsButton`.
- **JS-14**: `odoo/addons/html_editor/static/src/utils/url.js:12` `checkURL` (single occurrence); `enterprise/voip/static/src/core/flow_editor/geometry/coordinates.js:60` `worldToScreen`.
- **JS-15**: `odoo/addons/hr_holidays/static/src/views/many2one_no_save.js:20` field `many2one_no_save` (single occurrence in odoo/enterprise); `odoo/addons/mrp/static/src/widgets/mrp_boolean_icon_field.js:32` `mrp_boolean_icon`.
- **JS-16**: `odoo/addons/analytic/static/src/components/analytic_distribution/analytic_distribution.js:555` `await this.addLine();` (sync `addLine()` at `:461`).
- **JS-17**: `odoo/addons/html_editor/static/src/others/collaboration/collaboration_odoo_plugin.js:194` (about 38 lines: `checkConnectionChange`, offline interval).
- **JS-18**: `odoo/addons/mrp/static/src/views/mrp_workorder_kanban/mrp_workorder_kanban_view.js:1` `/** @odoo-module **/`.
- **JS-19**: `odoo/addons/api_doc/static/src/utils/doc_code_gen.js:53` `console.log(data)` (no semicolon, clear leftover).
- **JS-20**: `odoo/addons/web/static/src/owl2/utils.js:3-18` `render()` `@deprecated`, other exports bare re-exports; `odoo/addons/website/static/src/snippets/s_countdown/countdown.js:80` `@todo remove legacy code with version 23.0` (vxml 001 branch).
- **JS-21**: `odoo/addons/bus/static/src/workers/websocket_worker.js:248` trailing `return;`; `enterprise/spreadsheet_edition/static/src/bundle/comments/components/spreadsheet_comment_composer.js:12` useless constructor.

Moved from the category file (false positives, framework anchors, provenance):

- **JS facts (context)**: the "Owl 3 facts" header was pinned "master = 20.1, verified"; `useProps.static`/`propComputed` read example at `odoo/addons/html_editor/static/src/local_overlay_container.js:15`.
- **JS-01 (false positives)**: hook `cleanAutoCourseAllocation(result, allocation) {}` in `point_of_sale/static/src/app/services/pos_store.js:1110`; `handleOrderLineConfiguration`.
- **JS-04 (false positive)**: `pos_loyalty ... isGlobalDiscountApplicable` `super.m?.()` is NOT dead: only `pos_discount` defines it.
- **JS-05 (judgement call)**: `sign/.../signable_PDF_iframe.js:481` `preRender()` extension point.
- **JS-06 (counter-example)**: `pos_restaurant/.../pos_store.js:1026 get showSaveOrderButton` (listed in the base proxy list).
- **JS-07 (false positive)**: `hr/.../float_time_selection.js:62` passes state whole to a child.
- **JS-10 (false positive)**: `mail/.../composer.js:141 extraActionsRef` read from `composer_actions.js:52`.
- **JS-11 (false positives)**: `this.addPadding` at `web/.../tree_editor.xml:28` reads a `t-call` local; calendar template references handlers from `google_calendar`/`microsoft_calendar` (Low).
- **JS-12 (false positive)**: `mail/.../composer.xml:6 focusRequest` (signal subscription `t-set`).
- **JS-13 (false positive)**: `calendar_renderer.js:23-25` runtime lookup of day/week/month/year components.
- **JS-14 (false positive)**: `checkPrimaryTemplateParents` consumed by `assetsbundle.py`.
- **JS-15 (false positives)**: `api_doc/static/src/api_action.js:4` `doc_api_key_wizard` used by `doc_modal_api_key.js:34`; unread category `mail_mock_server.js:80 mail.on_rpc_after_global`.
- **JS-17 (not dead / decisions)**: `web/.../search_model.js:78` TS interface docs, `sample_server.js:141`; `web/static/src/start.js:55` `// delete odoo.debug; // FIXME`; `enterprise/l10n_it_pos/static/src/app/fiscal_printer/epson_fiscal_printer.js` (311 lines, nearly all comments).
- **JS-19 (false positives)**: `website_event_track/.../service_worker.js`; `point_of_sale/.../pretty_console_log.js:84`.
- **JS-20**: deprecated fields `mail/static/src/core/common/composer.js:184`, `chatter.js:33`; legacy data-format branches `search_model.js:2815`, `client_action_patch.js:13`; stale doc `web/.../widgets/widget.js:49-52`.
- **JS-21 (judgement calls)**: `stock/.../counted_quantity_widget.js:34` commented empty catch; `ai_script_manager.js:250` `try { this.cleanups.get(el)?.(); }`.
- **JS-23**: deliberate `toRaw` at `odoo/addons/mass_mailing/static/src/fields/html_field/mass_mailing_html_field.js:96`; commit `61e696ae25` (discuss/mail) removed obsolete `toRaw` wrappers.

## categories_xml.md

- **XML-01**: `odoo/addons/point_of_sale/views/pos_order_view.xml:439` `<!-- REMOVE IN MASTER -->` above the inherited view `pos_rounding_form_view_inherited` (its content is an `invisible="1"` warning); `odoo/addons/hr_holidays/views/resource_views.xml:71` `<!-- deprecated: should be deleted in master -->` above action `resource_calendar_global_leaves_action_from_calendar`.
- **XML-02**: `enterprise/l10n_au_hr_payroll_account/wizard/l10n_au_previous_payroll_transfer_views.xml:60` `widget="one2many_list"` (no such field widget; same for `many2many_list` in `l10n_au_stp_views.xml:184`); `enterprise/mrp_workorder/views/hr_employee_views.xml:22` `js_class="mrp_employee_tree"` (no JS registers it).
- **XML-03**: `enterprise/l10n_be_hr_payroll/static/src/components/report_dmfa_warning_action/report_dmfa_warning_action.xml:19` `t-on-click="this.actionSubmit"` while the JS defines `actionSubmitDmfa` (`report_dmfa_warning_action.js:29`): rename left behind; `odoo/addons/html_editor/static/src/components/history_dialog/history_dialog.xml:7` `t-on-after-render="this._onAfterRender"` (no such method anywhere in html_editor).
- **XML-04**: `odoo/addons/point_of_sale/static/src/app/screens/payment_screen/payment_screen.xml:121` `hasOptionalButtons` (single occurrence in all roots); `odoo/addons/web/static/src/search/properties_group_by_item/properties_group_by_item.xml:16` `optionName` (never read in the loop body, lines 16-24).
- **XML-05**: `odoo/addons/maintenance/views/maintenance_views.xml:990-1003` `menu_m_reports_oee` and `menu_m_reports_losses` (menuitems with no action, no children, no other reference in odoo/enterprise outside `i18n`); `odoo/addons/account/views/account_move_views.xml:1980` `action_account_moves_journal_sales` (legacy variants of the dashboard actions); `odoo/addons/hr/views/hr_templates.xml:3` template `hr_employee_plan_activity_summary` (no caller in odoo/enterprise).
- **XML-06**: `odoo/addons/product_matrix/views/matrix_templates.xml:5` `<div t-if="False" ...>` (dead block); `odoo/addons/website/static/src/components/website_loader/website_loader.xml:130` `<t t-if="false">`; `enterprise/l10n_tr_currency_live_rate/views/account_payment_views.xml:11` `<field name="company_currency_id" invisible="1 == 1"/>`.
- **XML-07**: `odoo/addons/sale/views/sale_portal_templates.xml:138` (commented `t-if="sale_order._has_to_be_paid() ..."` Down payment block); `odoo/addons/stock/static/src/stock_forecasted/forecasted_details.xml:119` (commented `<tr t-if="! multipleProducts ...">` under "Check in progress with DALA").
- **XML-08**: `odoo/addons/mrp/views/stock_move_views.xml:24` (`<field name="arch" type="xml"><data/></field>` of an inheriting view); (`<t> </t>` with a single space is an intentional separator, e.g. `odoo/addons/web/static/src/views/calendar/calendar_common/calendar_common_renderer.xml:11`: the scanner reports only a truly empty `<t/>`).
- **XML-09**: `odoo/addons/l10n_fr_pdp/views/account_move_views.xml:4` (7 inactive inheriting views with `TODO master: remove this obsolete view`); `odoo/addons/crm/data/crm_lead_prediction_data.xml:36` cron `website_crm_score_cron`, `active=False`, never enabled.
- **XML-10**: `enterprise/l10n_be_hr_payroll/views/l10n_be_joint_committee_views.xml:63` redefines `l10n_be_joint_committee_action` (overridden fields: name, res_model, view_mode).
- **XML-11**: `odoo/addons/project/__manifest__.py:91` `'project/static/src/views/project_task_model_mixin'` (extensionless; the file is listed again with `.js` at :227); `odoo/addons/website/static/src/services/frontend/offline_service.js` (matched by no pattern, yet `useService("offline")` is used in `website_builder_action.js:79`: report as a probable bug, not as dead).
- **XML-13**: `odoo/addons/fleet/data/fleet_data.xml:4` `forcecreate="True" id="ir_cron_contract_costs_generator"`; `odoo/addons/account/data/account_data.xml:5`.
- **XML-17**: `odoo/addons/hr/views/hr_department_views.xml:28` `<field name="name" invisible="1"/> <!-- Remove in master -->` (marker makes it reportable).

Moved from the category file (false positives, framework anchors, provenance):

- **XML facts (context)**: verified on master (20.1); `ir.ui.view._check_xml` at `odoo/addons/base/models/ir_ui_view.py:442`; implicit cron xmlid at `ir_model.py:2782`; `_get_combined_arch` at `ir_ui_view.py:1064`, `_validate_view` at `:1853`; `forcecreate` default at `odoo/tools/convert.py:394-408`.
- **Model switching (false positive)**: `odoo/addons/account/views/account_move_views.xml:200` `<groupby name="move_id">` with `action_post` on account.move.
- **Implicit xmlids**: `stock.ir_cron_scheduler_action_ir_actions_server` referenced from `odoo/addons/stock/views/stock_rule_views.xml:118` (cron `ir_cron_scheduler_action`); concatenated id at `odoo/addons/l10n_es_edi_tbai/models/l10n_es_edi_tbai_document.py:697`; `context.action_name` in `account_journal_dashboard.py:1224-1308`; CSV ids `product_unspsc.unspsc_code_*`; `stock.stock_location_stock` created by the warehouse.
- **XML-01 (false positives)**: `odoo/addons/account/views/account_move_views.xml:190` "technical field kept for onchange"; `odoo/addons/l10n_it_stock_ddt/report/l10n_it_ddt_report.xml:130` "kept for XPath backward compatibility".
- **XML-02 (false positive)**: view-type-prefixed key `list.many2many_avatar_user`.
- **XML-03 (false positive)**: `mail.Chatter` patched in `odoo/addons/mail/static/src/chatter/web_portal_project/chatter.js`.
- **XML-04 (false positive)**: `odoo/addons/website/views/website_templates.xml:91` `t-set="nothing" t-value="html_data.update(...)"`.
- **XML-05 (false positives)**: `odoo/addons/l10n_tz_account/data/l10n_tz_chart_data.xml:3` (and l10n_mt/rs/rw/cy twins); `default_faq` loaded by `_set_default_faq`; `zpl_*` templates picked by print format at `odoo/addons/mrp/models/mrp_production.py:3202,3232`; `template_invoice_main_post/_cancel` built by concatenation.
- **XML-06 (false positives)**: `enterprise/planning_field_service/views/planning_slot_portal_templates.xml:160-164` (`intervention_*` anchors); `odoo/addons/digest/views/digest_views.xml:57` `kpi_sales`; `enterprise/mrp_workorder/static/src/mrp_display/dialog/mrp_log_note_dialog.xml:14`; `odoo/addons/hr/views/hr_job_views.xml:32` (page un-hidden by hr_recruitment).
- **XML-07 (false positive)**: `odoo/addons/sale_timesheet/views/project_task_views.xml:178,182` "is already inside a block".
- **XML-08 (false positive)**: `odoo/addons/payment_xendit/views/payment_xendit_templates.xml:4` "Emptied but kept for backward compatibility".
- **XML-09 (false positive)**: `crm_lead_prediction_data.xml` crons enabled by settings.
- **XML-10 (false positives)**: `crm_stage_demo.xml:3` vs `crm_stage_data.xml:11`; `odoo/addons/purchase/views/purchase_views.xml:25-29` menuitem then `ir.ui.menu` record patch.
- **XML-11**: `odoo/addons/marketing_card/__manifest__.py:36-38` `other_files`; `offline_service.js` (missing-bundle bug); virtual attachment `web/static/asset_styles_company_report.scss` (`odoo/addons/web/data/report_layout.xml:54`); `spreadsheet_account` 3-tuple includes.
- **XML-12**: `<DropdownItem attrs>` in `html_editor/static/src/main/*/..._selector.xml` (false positive); remaining `t-esc` at `odoo/addons/web/static/src/webclient/clickbot/clickbot_overlay.xml:42` and `enterprise/hr_payroll/static/src/js/version_update_dialog.xml:46`.
- **XML-14**: test-only rows `odoo/odoo/addons/test_base/security/ir.access.csv:54-146`; format reference `odoo/addons/account/security/ir.access.csv:1-3`.
- **XML-15**: inactive view to try `odoo/addons/l10n_fr_pdp/views/account_move_views.xml:4`.
- **XML-17 (justified)**: `odoo/addons/stock/views/stock_move_views.xml:155-167`, `odoo/addons/digest/views/digest_views.xml:44`, `odoo/addons/product/views/product_views.xml:43`.

## categories_scss.md

- **CSS-01**: `odoo/addons/mail/static/src/scss/mail_activity.css:15` `.o_activity_btn` (no emitter in odoo/enterprise; its parent `.o_mail_activity` at `:31` is dead too); `odoo/addons/web/static/src/views/form/form_controller.scss:525` `.note-editable.panel-body` (BS3 class, no emitter).
- **CSS-02**: `enterprise/web_studio/static/src/client_action/report_editor/report_iframe.scss:252`.
- **CSS-03**: `odoo/addons/web/static/src/scss/primary_variables.scss:219` `$o-statbutton-height` and `:220` `$o-statbutton-spacing` (no reader; `public_api`); `odoo/addons/mail/static/src/core/common/core.scss:1` `$o-discuss-talkingColor` (Medium: no `!default`, no reader).
- **CSS-04**: `enterprise/web_enterprise/static/src/scss/bootstrap_overridden.scss:100` `$form-check-input-border-color` (BS 5.3 only has `$form-check-input-border`, `_variables.scss:950`); `odoo/addons/website/static/src/scss/bootstrap_overridden.scss:322` `$jumbotron-bg` (jumbotron removed in BS5).
- **CSS-05**: `odoo/addons/web/static/src/scss/utils.scss:103` `o-webclient-padding` (and `:204 o-kanban-record-color`, `:217 o-kanban-record-title`); `odoo/addons/web/static/src/search/search_panel/search_panel.variables.scss:7` `o-details-modal`.
- **CSS-06**: `odoo/addons/website_mass_mailing/static/src/scss/website_mass_mailing_edit_mode.scss` (referenced nowhere; same rules live in `.../website_builder/mailing_list_subscribe_option.edit.css`); `odoo/addons/rating/static/src/scss/rating_rating_views.scss` (in no manifest, yet `.o_rating_rating_kanban` is still emitted: a forgotten manifest entry).
- **CSS-07**: `odoo/addons/website_sale/static/src/scss/website_sale.scss:830` and `website_sale_wishlist.scss:227` `--o-wsale-card-info-marign` (typo of `margin`; never read); `odoo/addons/web/static/src/views/kanban/kanban_controller.css:139` `--KanbanRecord-gap-v`.
- **CSS-08**: `enterprise/web_enterprise/static/src/views/dashboard/dashboard_controller.dark.css:6-8` `--DashboardView-background-color`, `--DashboardView__controlPanel-background-color`, `--DashboardView__pieChart-background-color` (never read anywhere).
- **CSS-09**: `odoo/addons/spreadsheet/static/src/o_spreadsheet/o_spreadsheet.css:3230/3234` `padding-right: 2px` then `3px`; `:1748/1751` `font-size: 12px` twice (identical, High).
- **CSS-10**: `odoo/addons/website/static/src/snippets/s_badge/000.scss:7` `.oi, .oi`; `odoo/addons/website/static/src/snippets/s_image_gallery/001.scss:170,182,190,196,224,322`; `odoo/addons/spreadsheet/static/src/o_spreadsheet/o_spreadsheet.css:1424` repeats `.o-top-10-select-mode.o-input`.
- **CSS-11**: `enterprise/web_studio/static/src/client_action/report_editor/report_iframe.scss:252` `q-td:last-child {}`; `odoo/addons/web/static/src/webclient/burger_menu/burger_menu.css:70-73` (an `@media` that only holds the dead `.o_debug_dropdown`).
- **CSS-12**: `odoo/addons/point_of_sale/static/src/css/customer_facing_display.css:41-47` (`-ms-display: flex`, `-o-display: flex` never existed; prefixed `flex-direction` x4); `odoo/addons/html_editor/static/src/scss/html_editor.backend.css:29` `min-height: -webkit-calc(...)`.
- **CSS-13**: `odoo/addons/web/static/src/views/form/form_controller.scss:525` `.note-editable.panel-body` (no emitter, dead).
- **CSS-14**: `odoo/addons/portal/static/src/scss/portal.scss:9` `$o-portal-mobile-toolbar: true;` then `:304` `@if ($o-portal-mobile-toolbar)`; `odoo/addons/html_editor/static/src/scss/secondary_variables.scss:27` `@if not $o-support-13-0-color-system` (flag `false !default` in `html_editor.variables.scss:59`, never set true in-repo).
- **CSS-15**: `odoo/addons/point_of_sale/static/src/scss/pos.scss:149-157` (`.pos .block-top-header` commented out); `odoo/addons/mrp/static/src/scss/mrp_routing.css:93-98` (a rule commented line by line).
- **CSS-16**: `odoo/addons/mass_mailing/static/src/scss/themes/theme_basic.scss:2` `TODO remove in master` (redefines `bg-variant`); `odoo/addons/web/static/src/scss/bootstrap_review.scss:148` `TODO: remove when the crappy overrides in bootstrap_review_backend are gone`.

Moved from the category file (false positives, framework anchors, provenance):

- **CSS facts (context)**: verified on master (20.1); `StylesheetAsset` at `odoo/odoo/addons/base/models/assetsbundle.py:977`, Sass compile at `:1072-1108`; legacy-class comment at `odoo/addons/mass_mailing/static/src/scss/themes/theme_default.scss:77` (`Compatibility <= 13.0, TODO remove?`; prefixes `o_bg_img_opt_*`, `o_anim_*`, `o_card_img_adjust_*`).
- **CSS-02**: `enterprise/web_studio/static/src/client_action/report_editor/report_iframe.scss:252` `q-td`.
- **CSS-05**: `bs_mixins_overrides.scss:90 bg-gradient-variant` (Bootstrap mixin override).
- **CSS-06 (false positives)**: `enterprise/sign/static/src/css/pdfjs_overrides.css` (JS `link.href`, `sign/static/src/components/sign_request/utils.js:387`); `website_google_map.css` (`<link>` in `views/google_map_templates.xml:10`); `user_custom_rules.scss`; `web/static/asset_styles_company_report.scss` (virtual attachment).
- **CSS-07 (false positives)**: print variables `website.scss:22`; `--scale` set from JS.
- **CSS-08 (false positive)**: `bootstrap_overridden.dark.scss` `$alert-bg-scale`.
- **CSS-09 (false positives)**: `odoo/addons/website/static/src/scss/website.scss:8-9` `--o-border-color`; `website_slides.scss:20/21`; `s_alert/001.scss:23/24`; `s_floating_blocks/000.css:40/41` (`vh` -> `lvh`); `pos_app.css:24/25` (`vh` -> `dvh`).
- **CSS-11 (scanner bug, fixed)**: `calendar_renderer.scss:172`.
- **CSS-12 (live in reports / previews)**: `odoo/addons/stock/static/src/scss/report_stockpicking_operations.scss:12-23`; `odoo/addons/web/static/src/webclient/actions/reports/bootstrap_review_report.scss:55,73,148`; `zoom` at `odoo/addons/mass_mailing/static/src/themes/iframe_assets/theme_selector.scss:157`.
- **CSS-13 (false positives)**: `portal.scss:130` BS4 compat layer; `.jumbotron` emitted by `odoo/addons/website/views/snippets/s_popup.xml:17` (rules `website.scss:1037`, `portal.scss:85,182`, `bootstrap_review_report.scss:37`); `.input-group-append/-prepend` emitted by `odoo/addons/website/static/src/components/dialog/seo.xml:282,287`.
- **CSS-15 (false positives)**: `odoo/addons/website/static/src/scss/user_custom_rules.scss:5-8` (intentional example); `odoo/addons/mail/static/src/core/common/composer.css:25` (prose with `{ }`).
- **CSS-16 (false positive)**: `webclient.scss:25` "normally useless but required by bootstrap-datepicker".

## Scanner precision and timing (as measured at build time)

Python: Precision measured on master (odoo/addons + enterprise full scans, ~50 s per repo; a module like stock takes ~1.5 s). Hits read by hand: PY-01 5/5, PY-02 6/6 real markers (actionability varies), PY-06 2/2 (1 idiom skipped), PY-07 1/1, PY-08 13/16 before fixes then no false positive in 8 re-read, PY-09 4/4, PY-10 6/6 (3 are `range(N)` repeat loops, Low), PY-14 multi-line blocks 4/4 real (+2 doc-example blocks, now filtered), single-line blocks are mostly prose (3/8 real, kept Low), PY-15 6/6 (word-count verified), PY-19 2/2 are candidates (intent unknown), PY-20 sudo 1/1, PY-21 4/4, PY-23 5/5. PY-22 is not obsolete code by itself: hints only. False-positive classes found and fixed during testing: alias mutation (`ops = res['k']; ops.append()`), recordset `.update()` read as a container mutation, `# noqa`/`ruff: noqa` on the previous line, class-body `X = X`, `super(Cls, self.with_context())` read as pass-through, `a.f = a.f` in compute methods (dropped: "keep value" idiom), `pass` after a docstring, prose like `# Brunei (BN)` parsed as a call, loop variable mutated with `x |= ...` / `x[k] = v`. Dropped as unreliable: pass-through with default values (a default may differ from the parent's). Python-version note: `SyntaxWarning`s from old migration scripts are suppressed; files with syntax errors are skipped and listed on stderr.

JS ESLint: Measured: point_of_sale 78 findings in 2 s (54 JS-01, 16 JS-02, 5 JS-21, 3 JS-19).
JS templates: Measured on master: calendar 4 s, html_editor 4 s, mail 46 s (large), point_of_sale 15 s.

JS Precision read by hand: JS-11 high 6/6 real (calendar `onRetryMicrosoftSync`, html_editor `_onAfterRender`, hr_recruitment `matchingJobName`, hr `hideTree`, account `account_payment_id`, website `link_class`), 1 false positive fixed (member assigned from the template: `getRef="(ref) => this.openingCashInput = ref"`); JS-11 low = member exists only in another addon/class (soft-dependency or subclass members, usually not obsolete). JS-07 6/6 checked by `rg` (mail `expandOptions`, `emailHeaderOpen`, `isReplyingTo`; pos `weightInput`, `selectedPresetId`; mail `searchResultCount`), 2 more (pos `combo`, documents `remaining` written-only) not re-read. JS-08 high 3/3 checked (`autoOpenAction`, `contentPadding`, `showTaxGroupLabels`); medium "callers pass it" plausible, 1 false positive fixed (prop consumed by name via `useForwardRefsToParent("messageRefs", ...)`). JS-09 1 real confirmed (`displayDebitCredit`) after removing ~85 false positives caused by custom prop hooks (`usePropsPlus`). JS-10 2/2 real (`invoiceService`), 1 false positive fixed (ref read only from the template). JS-13: 6 checked by `rg` real (`FileInput`-class cases such as `DocumentFileUploader`, `EmojiPicker`, `SaleDetailsButton`, `ImStatus`, `Priority`), 1 false positive fixed (`this.constructor.components.Popover`). JS-01 from ESLint is mostly hook-shaped parameters: Low. Recall is limited by design (`commandService` in documents `pdf_manager.js:60` is missed: the name occurs in other files).

## methods mode: worked examples (moved from methods/references/classification_and_output.md)

Real findings on master at build time; re-check before relying on them.

```markdown
planning
- planning | models/planning_planning.py#L56-L62 (def _is_slot_in_planning)
  - Reasoning: Nothing calls it in Python, views, templates or tests. Its 5
    callers were checks in controllers/main.py, all removed in 537052f3e3e3
    ("remove employee planning portal").

- planning | models/planning_slot.py#L1638-L1640 (def action_unlink)
  - Reasoning: It has never been used. 47601508528f added it together with a
    delete button, but that button calls name="unlink". The other
    action_unlink hits belong to unrelated wizard models. It's a public
    method, so external RPC callers can't be ruled out.

planning_field_service_sale_timesheet
- planning_field_service_sale_timesheet | models/product_product.py#L154-L155 (def fsm_add_quantity)
  - Reasoning: Only tests call it: 33 calls across 6 files in
    planning_field_service_sale_timesheet, _sale_stock and _sale_worksheet.
    980f8674c246 ("adapt the product catalog for fsm") replaced the kanban +
    button with the product catalog, which calls set_fsm_quantity directly.
    The tests could call set_fsm_quantity(qty + 1) instead.

- planning_field_service_sale_timesheet | models/planning_slot.py#L353-L362 (def action_new_quotation)
  - Reasoning: Only tests call it (test_planning_field_service_at_install.py:101,
    planning_field_service_sale_stock/tests/test_fsm_stock.py:1906). Its two
    view buttons were removed in 2b16a6869163, a follow-up fix that does not
    mention them. Ask the author whether removing the buttons was intended.
```
