from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "fms")
class TestFlourMillRoleFlow(TransactionCase):
    """The business process of the requirement document, each step done by
    the role that owns it (not the superuser), so access rights are checked
    the same way as in the UI."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        if not cls.company.chart_template:
            cls.env["account.chart.template"].try_loading(
                "pk", company=cls.company, install_demo=False
            )

        def user(login, xmlid):
            record = cls.env["res.users"].create(
                {
                    "name": login.replace("_", " ").title(),
                    "login": login,
                    "company_id": cls.company.id,
                    "company_ids": [(6, 0, cls.company.ids)],
                    "group_ids": [(6, 0, [cls.env.ref(xmlid).id])],
                }
            )
            cls.env["hr.employee"].create({"name": record.name, "user_id": record.id, "wage": 25000})
            return record

        cls.kanta = user("flow_kanta", "fms_base.group_fms_kanta_operator")
        cls.supervisor = user("flow_supervisor", "fms_base.group_fms_production_supervisor")
        cls.salesman = user("flow_sales", "fms_base.group_fms_sales_person")
        cls.accountant = user("flow_accountant", "fms_base.group_fms_accountant")
        cls.hr_user = user("flow_hr", "fms_base.group_fms_hr")

        cls.wheat = cls.env.ref("fms_wheat_stock.product_wheat_raw_material").product_variant_id
        cls.atta = cls.env.ref("fms_production.product_atta")
        cls.bag50 = cls.env.ref("fms_base.uom_bag_50")
        cls.supplier = cls.env["res.partner"].create(
            {"name": "Role Flow Supplier", "fms_partner_role": "supplier", "dealer_type": "punjab"}
        )
        cls.dealer = cls.env["res.partner"].create(
            {"name": "Role Flow Dealer", "fms_partner_role": "buyer", "fms_buyer_type": "distributor"}
        )
        cls.machine = cls.env["maintenance.equipment"].create(
            {"name": "Role Flow Roller Mill", "category_id": cls.env.ref("fms_maintenance.equipment_category_roller_mill").id}
        )

    def test_full_flow_by_roles(self):
        # Step 1-2: the accountant buys wheat
        po = self.env["purchase.order"].with_user(self.accountant).create(
            {
                "partner_id": self.supplier.id,
                "order_line": [Command.create({"product_id": self.wheat.id, "product_qty": 8000.0, "price_unit": 100.0})],
            }
        )
        self.assertEqual(po.supplier_type, "punjab")
        po.button_confirm()

        # Step 3-4: the kanta operator weighs the truck and checks quality
        entry = self.env["fms.weighbridge.entry"].with_user(self.kanta).create(
            {
                "purchase_order_id": po.id,
                "vehicle_number": "MUL-77",
                "gross_weight": 20000.0,
                "tare_weight": 12000.0,
                "quality_grade": "b",
                "moisture_percentage": 11.0,
            }
        )
        entry.action_confirm()
        self.assertEqual(entry.state, "confirmed")
        self.env["ir.actions.report"].with_user(self.kanta)._render_qweb_pdf(
            "fms_weighbridge.action_report_weighbridge_slip", entry.ids
        )

        # Step 5: the accountant validates the receipt into the Godown
        receipt = po.with_user(self.accountant).picking_ids
        receipt.button_validate()
        self.assertEqual(receipt.state, "done")
        lot = entry.stock_lot_id
        self.assertEqual(lot.quality_grade, "b")

        # Step 6: the production supervisor washes and cleans the wheat
        Batch = self.env["fms.cleaning.batch"].with_user(self.supervisor)
        batch = Batch.create(
            {
                "source_lot_id": lot.id,
                "input_quantity": 4000.0,
                "output_quantity": 3950.0,
                "step_ids": [Command.create({"step_type": "washing", "water_used": 500})],
            }
        )
        batch._onchange_source_lot_id()
        batch.action_confirm()
        self.assertEqual(batch.state, "confirmed")

        # Step 7-8: milling with a shift log, by the supervisor
        mo = self.env["mrp.production"].with_user(self.supervisor).create(
            {
                "product_id": self.atta.id,
                "bom_id": self.env.ref("fms_production.mrp_bom_atta").id,
                "product_qty": 2700.0,
            }
        )
        mo.action_confirm()
        batch.production_id = mo
        log = self.env["fms.production.log"].with_user(self.supervisor).create(
            {
                "production_id": mo.id,
                "shift": "morning",
                "machine_id": self.machine.id,
                "employee_id": self.supervisor.employee_id.id,
                "wheat_input_qty": 3950.0,
                "output_line_ids": [
                    Command.create({"product_id": self.atta.id, "quantity": 2700.0}),
                    Command.create({"product_id": self.env.ref("fms_production.product_maida").id, "quantity": 400.0}),
                    Command.create({"product_id": self.env.ref("fms_production.product_chokar_moti").id, "quantity": 700.0}),
                ],
            }
        )
        self.assertGreater(log.log_yield_percentage, 90.0)
        mo.action_fms_apply_production_logs()
        mo.button_mark_done()
        self.assertEqual(mo.state, "done")

        # Step 9: the supervisor packs 50 kg bags
        packing = self.env["fms.packing.order"].with_user(self.supervisor).create(
            {"product_id": self.atta.id, "bag_uom_id": self.bag50.id, "bag_count": 10}
        )
        packing.action_done()
        self.assertEqual(packing.state, "done")

        # Machine repair with downtime, by the supervisor
        now = fields.Datetime.now()
        repair = self.env["maintenance.request"].with_user(self.supervisor).create(
            {
                "name": "Belt changed",
                "equipment_id": self.machine.id,
                "downtime_start": now - timedelta(hours=2),
                "downtime_end": now,
                "parts_cost": 2500.0,
            }
        )
        self.assertAlmostEqual(repair.downtime_hours, 2.0)

        # Step 10: the sales person sells in bags and delivers with bilty
        so = self.env["sale.order"].with_user(self.salesman).create(
            {
                "partner_id": self.dealer.id,
                "fms_payment_mode": "cash",
                "order_line": [
                    Command.create(
                        {"product_id": self.atta.id, "product_uom_qty": 4, "product_uom_id": self.bag50.id, "price_unit": 5000.0}
                    )
                ],
            }
        )
        so.action_confirm()
        delivery = so.picking_ids
        delivery.write({"transporter_name": "Local", "bilty_vehicle_number": "LHR-1"})
        delivery.button_validate()
        self.assertEqual(delivery.state, "done")
        self.assertTrue(delivery.bilty_number)
        self.env["ir.actions.report"].with_user(self.salesman)._render_qweb_pdf(
            "fms_sales.action_report_fms_bilty", delivery.ids
        )
        invoice = so.with_user(self.salesman)._create_invoices()
        invoice.action_post()

        # Step 11-12: the accountant collects payment and reads the books
        self.env["account.payment.register"].with_user(self.accountant).with_context(
            active_model="account.move", active_ids=invoice.ids
        ).create({})._create_payments()
        self.assertEqual(so.payment_status_summary, "paid")
        expense = self.env["hr.expense"].with_user(self.accountant).create(
            {
                "name": "Electricity bill",
                "product_id": self.env["product.product"].search([("can_be_expensed", "=", True)], limit=1).id,
                "total_amount_currency": 15000.0,
                "employee_id": self.accountant.employee_id.id,
            }
        )
        self.assertTrue(expense)
        pnl = self.env["fms.profit.loss.wizard"].with_user(self.accountant).create({}).get_profit_loss_data()
        self.assertAlmostEqual(pnl["sections"]["revenue"]["total"], 20000.0)
        ledger = self.env["fms.dealer.ledger.wizard"].with_user(self.accountant).create(
            {"partner_id": self.dealer.id}
        ).get_ledger_data()
        self.assertAlmostEqual(ledger["closing"], 0.0)
        cash_book = self.env["fms.cash.book.wizard"].with_user(self.accountant).create({"book_type": "cash"})
        self.assertEqual(cash_book.journal_id.type, "cash")
        cash_book.get_book_data()

        # Staff and payroll, by HR
        employee = self.supervisor.employee_id
        advance = self.env["fms.salary.advance"].with_user(self.hr_user).create(
            {"employee_id": employee.id, "amount": 3000.0}
        )
        advance.action_approve()
        self.assertEqual(advance.move_id.state, "posted")
        self.env["fms.payslip.generate"].with_user(self.hr_user).create(
            {"employee_ids": [(6, 0, employee.ids)]}
        ).action_generate()
        slip = self.env["fms.payslip"].with_user(self.hr_user).search([("employee_id", "=", employee.id)])
        slip.write({"advance_id": advance.id, "advance_deduction_amount": 1000.0})
        slip.action_confirm()
        slip.action_mark_paid()
        self.assertEqual(slip.state, "paid")
        self.assertEqual(advance.balance, 2000.0)

        # Step 13: every role gets its dashboard
        for user in (self.kanta, self.supervisor, self.salesman, self.accountant, self.hr_user):
            self.env["fms.dashboard"].with_user(user).get_dashboard_data()
