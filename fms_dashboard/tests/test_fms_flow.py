from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install", "fms")
class TestFlourMillFlow(TransactionCase):
    """The whole business process of the requirement document, step 1 to 13:
    wheat purchase -> kanta -> godown -> washing -> milling -> packing ->
    sale -> payment -> accounts -> payroll -> reports."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        if not cls.company.chart_template:
            cls.env["account.chart.template"].try_loading(
                "pk", company=cls.company, install_demo=False
            )
        cls.kg = cls.env.ref("uom.product_uom_kgm")
        cls.maund = cls.env.ref("fms_base.uom_maund")
        cls.bag50 = cls.env.ref("fms_base.uom_bag_50")
        cls.wheat = cls.env.ref("fms_wheat_stock.product_wheat_raw_material").product_variant_id
        cls.atta = cls.env.ref("fms_production.product_atta")
        cls.bom = cls.env.ref("fms_production.mrp_bom_atta")
        cls.godown = cls.env.ref("fms_wheat_stock.stock_location_godown")
        cls.cleaning_area = cls.env.ref("fms_cleaning.stock_location_cleaning_area")
        cls.finished_store = cls.env.ref("fms_production.stock_location_finished_goods")
        cls.supplier = cls.env["res.partner"].create(
            {
                "name": "Chaudhry Grain Traders",
                "cnic": "35202-1234567-1",
                "fms_partner_role": "supplier",
                "dealer_type": "local",
            }
        )
        cls.government = cls.env["res.partner"].create(
            {"name": "Punjab Food Department", "fms_partner_role": "supplier", "dealer_type": "government"}
        )
        cls.dealer = cls.env["res.partner"].create(
            {"name": "Lahore Atta Distributors", "fms_partner_role": "buyer", "fms_buyer_type": "distributor"}
        )
        cls.machine = cls.env["maintenance.equipment"].create(
            {"name": "Roller Mill 1", "category_id": cls.env.ref("fms_maintenance.equipment_category_roller_mill").id}
        )
        cls.operator = cls.env["hr.employee"].create({"name": "Operator Aslam", "wage": 30000})

    # ------------------------------------------------------------------
    def _receive_wheat(self, kg_ordered=10000.0, gross=22000.0, tare=12000.0):
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.supplier.id,
                "moisture_percentage": 11.0,
                "quality_grade": "a",
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.wheat.id,
                            "product_qty": kg_ordered / 40.0,
                            "product_uom_id": self.maund.id,
                            "price_unit": 4000.0,
                        }
                    )
                ],
            }
        )
        po.button_confirm()
        entry = self.env["fms.weighbridge.entry"].create(
            {
                "purchase_order_id": po.id,
                "vehicle_number": "LES-1234",
                "driver_name": "Driver",
                "gross_weight": gross,
                "tare_weight": tare,
                "quality_grade": "a",
                "moisture_percentage": 10.5,
            }
        )
        entry.action_confirm()
        receipt = po.picking_ids
        receipt.button_validate()
        return po, entry, receipt

    # ------------------------------------------------------------------
    def test_01_dealer_and_procurement(self):
        self.assertEqual(self.env.ref("fms_production.product_atta").uom_id, self.kg)
        with self.assertRaises(ValidationError):
            self.env["res.partner"].create({"name": "Bad CNIC", "cnic": "123"})

        po, entry, receipt = self._receive_wheat()
        self.assertEqual(po.supplier_type, "local")
        self.assertEqual(entry.net_weight, 10000.0)
        self.assertEqual(entry.net_weight_kg, 10000.0)
        self.assertTrue(entry.stock_lot_id, "Confirming the kanta weight must fill the receipt")
        self.assertEqual(entry.stock_lot_id.quality_grade, "a")
        self.assertEqual(entry.stock_lot_id.moisture_percentage, 10.5)
        self.assertEqual(receipt.state, "done")
        # 250 maund = 10000 kg, stored in the Godown
        self.assertAlmostEqual(
            self.wheat.with_context(location=self.godown.id).qty_available, 10000.0
        )
        self.assertEqual(po.total_net_weight, 10000.0)

        # Government quota with a fixed rate per maund
        gov_po = self.env["purchase.order"].create(
            {
                "partner_id": self.government.id,
                "release_order_number": "RO-2026-001",
                "godown_location": "PASSCO Godown Okara",
                "quota_fixed_rate": 3900.0,
                "order_line": [Command.create({"product_id": self.wheat.id, "product_qty": 5000.0})],
            }
        )
        self.assertEqual(gov_po.supplier_type, "government")
        gov_po.action_apply_quota_rate()
        self.assertAlmostEqual(gov_po.order_line.price_unit, 3900.0 / 40.0)

        # Advance payment and payment status
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.supplier.id,
                "amount": 100000.0,
                "fms_purchase_order_id": po.id,
            }
        )
        payment.action_post()
        self.assertEqual(po.advance_paid, 100000.0)
        self.assertEqual(po.fms_payment_status, "not_billed")
        po.action_create_invoice()
        bill = po.invoice_ids
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        self.assertEqual(po.fms_payment_status, "credit")
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill.ids
        ).create({"amount": 400000.0, "fms_payment_mode": "cheque", "cheque_number": "CHQ-778"})._create_payments()
        self.assertEqual(po.fms_payment_status, "partial")
        cheque_payment = self.env["account.payment"].search([("cheque_number", "=", "CHQ-778")])
        self.assertEqual(cheque_payment.fms_payment_mode, "cheque")

    def test_02_cleaning_production_packing_sale(self):
        po, entry, receipt = self._receive_wheat()
        lot = entry.stock_lot_id

        # Washing & cleaning with by-products
        batch = self.env["fms.cleaning.batch"].create(
            {
                "source_lot_id": lot.id,
                "input_quantity": 5000.0,
                "output_quantity": 4900.0,
                "step_ids": [Command.create({"step_type": "washing", "water_used": 800})],
                "byproduct_line_ids": [
                    Command.create({"product_id": self.env.ref("fms_cleaning.product_mamni").id, "quantity": 60.0}),
                    Command.create({"product_id": self.env.ref("fms_cleaning.product_refraction").id, "quantity": 30.0}),
                ],
            }
        )
        batch._onchange_source_lot_id()
        self.assertEqual(batch.source_location_id, self.godown)
        batch.action_confirm()
        self.assertEqual(batch.state, "confirmed")
        self.assertEqual(batch.wastage_quantity, 100.0)
        self.assertEqual(batch.net_loss_quantity, 10.0)
        self.assertAlmostEqual(
            self.wheat.with_context(location=self.cleaning_area.id).qty_available, 4900.0
        )
        self.assertAlmostEqual(self.env.ref("fms_cleaning.product_mamni").qty_available, 60.0)

        # Milling batch fed by the cleaning batch, with hourly logs
        mo = self.env["mrp.production"].create(
            {"product_id": self.atta.id, "bom_id": self.bom.id, "product_qty": 3430.0}
        )
        self.assertEqual(mo.location_src_id, self.cleaning_area)
        self.assertEqual(mo.location_dest_id, self.finished_store)
        mo.action_confirm()
        batch.production_id = mo
        self.assertEqual(mo.cleaning_batch_count, 1)

        outputs = {
            "fms_production.product_atta": 1715.0,
            "fms_production.product_maida": 150.0,
            "fms_production.product_suji": 35.0,
            "fms_production.product_suji_coarse": 35.0,
            "fms_production.product_chokar_barreek": 170.0,
            "fms_production.product_chokar_moti": 245.0,
            "fms_production.product_kal": 35.0,
            "fms_production.product_wheat_germ": 12.0,
        }
        for shift in ("morning", "evening"):
            self.env["fms.production.log"].create(
                {
                    "production_id": mo.id,
                    "shift": shift,
                    "machine_id": self.machine.id,
                    "employee_id": self.operator.id,
                    "wheat_input_qty": 2450.0,
                    "output_line_ids": [
                        Command.create({"product_id": self.env.ref(xmlid).id, "quantity": qty})
                        for xmlid, qty in outputs.items()
                    ],
                }
            )
        self.assertAlmostEqual(mo.logged_wheat_input_qty, 4900.0)
        with self.assertRaises(ValidationError):
            self.env["fms.production.log"].create(
                {
                    "production_id": mo.id,
                    "wheat_input_qty": 10.0,
                    "output_line_ids": [Command.create({"product_id": self.env.ref("fms_production.product_dalia").id, "quantity": 5.0})],
                }
            )
        mo.action_fms_apply_production_logs()
        result = mo.button_mark_done()
        self.assertTrue(result is True or isinstance(result, dict))
        self.assertEqual(mo.state, "done")
        total_out = sum(outputs.values()) * 2
        self.assertAlmostEqual(mo.total_wheat_input_qty, 4900.0)
        self.assertAlmostEqual(mo.total_output_qty, total_out)
        self.assertAlmostEqual(mo.yield_percentage, total_out / 4900.0 * 100.0, places=2)
        self.assertAlmostEqual(mo.wastage_qty, 4900.0 - total_out)
        # Traceability: every milled product carries the batch lot
        maida_lines = mo.move_byproduct_ids.filtered(
            lambda m: m.product_id == self.env.ref("fms_production.product_maida")
        ).move_line_ids
        self.assertEqual(maida_lines.lot_id.name, mo.name)
        self.assertIn(lot, mo.move_raw_ids.move_line_ids.lot_id)
        self.assertAlmostEqual(
            self.atta.with_context(location=self.finished_store.id).qty_available, 3430.0
        )

        # Packing into 50 kg bags
        packing = self.env["fms.packing.order"].create(
            {"product_id": self.atta.id, "bag_uom_id": self.bag50.id, "bag_count": 20, "other_cost_per_bag": 5.0}
        )
        self.assertEqual(packing.quantity_kg, 1000.0)
        self.assertEqual(packing.bardana_product_id, self.env.ref("fms_packaging.product_bardana_50"))
        packing.action_done()
        self.assertEqual(packing.state, "done")
        self.assertEqual(packing.bardana_move_id.state, "done")

        # Sale in bags, delivery with bilty, invoice, partial payment
        so = self.env["sale.order"].create(
            {
                "partner_id": self.dealer.id,
                "fms_payment_mode": "credit",
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.atta.id,
                            "product_uom_qty": 10,
                            "product_uom_id": self.bag50.id,
                            "price_unit": 5500.0,
                        }
                    )
                ],
            }
        )
        self.assertEqual(so.order_line.bag_size, "50")
        self.assertEqual(so.order_line.bag_count, 10)
        self.assertEqual(so.fms_buyer_type, "distributor")
        so.action_confirm()
        delivery = so.picking_ids
        delivery.write({"transporter_name": "Daewoo Cargo", "bilty_vehicle_number": "LHR-99"})
        delivery.button_validate()
        self.assertEqual(delivery.state, "done")
        self.assertTrue(delivery.bilty_number)
        self.assertEqual(delivery.fms_bag_count, 10)
        self.assertEqual(delivery.move_ids.move_line_ids.lot_id.name, mo.name)
        self.assertAlmostEqual(
            self.atta.with_context(location=self.finished_store.id).qty_available, 2930.0
        )
        invoice = so._create_invoices()
        invoice.action_post()
        self.assertEqual(so.payment_status_summary, "not_paid")
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids
        ).create({"amount": 20000.0})._create_payments()
        self.assertEqual(so.payment_status_summary, "partial")
        so_payment = invoice.matched_payment_ids
        self.assertEqual(so_payment.state, "paid")
        self.assertEqual(so_payment.move_id.state, "posted")
        self.assertAlmostEqual(so.fms_amount_due, 55000.0 - 20000.0)

        # Dealer ledger and outstanding
        outstanding = self.env["fms.dealer.outstanding"].search([("partner_id", "=", self.dealer.id)])
        self.assertAlmostEqual(outstanding.receivable_amount, 35000.0)
        ledger = self.env["fms.dealer.ledger.wizard"].create(
            {"partner_id": self.dealer.id, "date_from": fields.Date.today() - timedelta(days=1)}
        ).get_ledger_data()
        self.assertAlmostEqual(ledger["closing"], 35000.0)
        self.assertAlmostEqual(ledger["total_debit"], 55000.0)

        # Profit & Loss has the sale
        pnl = self.env["fms.profit.loss.wizard"].create({}).get_profit_loss_data()
        self.assertAlmostEqual(pnl["sections"]["revenue"]["total"], 55000.0)

        # Reports render
        for xmlid, record in (
            ("fms_sales.action_report_fms_bilty", delivery),
            ("fms_weighbridge.action_report_weighbridge_slip", entry),
            ("fms_dashboard.action_report_fms_daily_production", self.env["fms.daily.production.wizard"].create({})),
            ("fms_dashboard.action_report_fms_stock", self.env["fms.stock.report.wizard"].create({"include_value": True})),
            ("fms_accounting.action_report_fms_profit_loss", self.env["fms.profit.loss.wizard"].create({})),
            ("fms_accounting.action_report_fms_dealer_ledger", self.env["fms.dealer.ledger.wizard"].create({"partner_id": self.dealer.id})),
        ):
            html, _ = self.env["ir.actions.report"]._render_qweb_html(xmlid, record.ids)
            self.assertTrue(html)
        cash_book = self.env["fms.cash.book.wizard"].create({"book_type": "bank"})
        self.assertTrue(cash_book.journal_id)
        self.env["ir.actions.report"]._render_qweb_html(
            "fms_accounting.action_report_fms_cash_book", cash_book.ids
        )

        # Dashboard
        data = self.env["fms.dashboard"].get_dashboard_data()
        self.assertAlmostEqual(data["production_today"]["wheat"], 4900.0)
        self.assertAlmostEqual(data["receivable"], 35000.0)
        self.assertTrue(data["finished_stock"])

        # Activity log
        self.assertTrue(
            self.env["fms.audit.log"].search_count([("model", "=", "sale.order"), ("res_id", "=", so.id)])
        )

    def test_03_payroll_expenses_zakat_maintenance(self):
        employee = self.operator
        self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": fields.Datetime.now().replace(day=1, hour=8) + timedelta(days=d),
                    "check_out": fields.Datetime.now().replace(day=1, hour=16) + timedelta(days=d),
                }
                for d in range(2)
            ]
        )
        advance = self.env["fms.salary.advance"].create(
            {"employee_id": employee.id, "amount": 5000.0, "payment_method": "cash"}
        )
        advance.action_approve()
        self.assertEqual(advance.state, "approved")
        self.assertEqual(advance.move_id.state, "posted")

        self.env["fms.payslip.generate"].create({"employee_ids": [(6, 0, employee.ids)]}).action_generate()
        slip = self.env["fms.payslip"].search([("employee_id", "=", employee.id)])
        self.assertEqual(slip.basic_salary, 30000.0)
        self.assertEqual(slip.present_days, 2)
        self.assertGreater(slip.working_days, 0)
        slip.write({"advance_id": advance.id, "advance_deduction_amount": 2000.0, "allowances": 1000.0})
        slip.action_confirm()
        self.assertEqual(slip.net_salary, 29000.0)
        self.assertEqual(slip.move_id.state, "posted")
        self.assertEqual(advance.balance, 3000.0)
        slip.action_mark_paid()
        self.assertEqual(slip.state, "paid")
        self.assertEqual(slip.payment_move_id.state, "posted")

        # Machine repair with downtime and cost, sent to Expenses
        now = fields.Datetime.now()
        request = self.env["maintenance.request"].create(
            {
                "name": "Roller bearing replaced",
                "equipment_id": self.machine.id,
                "downtime_start": now - timedelta(hours=5),
                "downtime_end": now,
                "parts_cost": 12000.0,
                "labour_cost": 3000.0,
            }
        )
        self.assertAlmostEqual(request.downtime_hours, 5.0)
        self.assertEqual(self.machine.fms_repair_cost, 15000.0)
        self.env.user.employee_id or employee.write({"user_id": self.env.user.id})
        request.action_fms_create_expense()
        self.assertEqual(request.fms_expense_id.total_amount, 15000.0)

        # Zakat
        zakat = self.env["fms.zakat"].create({"name": "Zakat 1448 AH"})
        zakat.action_compute_from_books()
        zakat.other_assets_amount = 1000000.0
        self.assertAlmostEqual(zakat.zakat_amount, round(zakat.zakatable_amount * 0.025, 2))
        zakat.action_confirm()
        zakat.action_pay()
        self.assertEqual(zakat.state, "paid")

        # Low wheat stock alert
        self.company.fms_wheat_min_qty = 1000000.0
        self.env["stock.quant"]._fms_check_low_wheat_stock()
        wheat_tmpl = self.env.ref("fms_wheat_stock.product_wheat_raw_material")
        self.assertTrue(
            self.env["mail.activity"].search_count(
                [("res_model", "=", "product.template"), ("res_id", "=", wheat_tmpl.id)]
            )
        )

    def test_04_kanta_operator_role(self):
        """A kanta operator weighs trucks and fills the receipt without
        Inventory or Purchase rights."""
        kanta_user = self.env["res.users"].create(
            {
                "name": "Kanta Operator",
                "login": "kanta_op",
                "group_ids": [(6, 0, [self.env.ref("fms_base.group_fms_kanta_operator").id])],
            }
        )
        self.assertFalse(kanta_user.has_group("purchase.group_purchase_user"))
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.supplier.id,
                "order_line": [Command.create({"product_id": self.wheat.id, "product_qty": 5000.0})],
            }
        )
        po.button_confirm()
        entry = self.env["fms.weighbridge.entry"].with_user(kanta_user).create(
            {"purchase_order_id": po.id, "vehicle_number": "FSD-1", "gross_weight": 17000.0, "tare_weight": 12000.0}
        )
        entry.action_confirm()
        self.assertTrue(entry.stock_lot_id)
        self.assertEqual(po.picking_ids.move_ids.quantity, 5000.0)
        # The dashboard only shows what the role may see
        data = self.env["fms.dashboard"].with_user(kanta_user).get_dashboard_data()
        self.assertIn("kanta_wheat_today_kg", data)
        self.assertNotIn("cash_balance", data)


@tagged("post_install", "-at_install", "fms")
class TestFlourMillDashboardUi(HttpCase):
    def test_dashboard_renders(self):
        """The dashboard client action loads in the browser without errors."""
        self.browser_js(
            "/odoo/action-fms_dashboard.action_fms_dashboard",
            "console.log('test successful')",
            ready="!!document.querySelector('.o_fms_dashboard h2')",
            login="admin",
        )
