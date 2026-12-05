from odoo import api, fields, models

PAYMENT_MODES = [
    ("cash", "Cash"),
    ("bank_transfer", "Bank Transfer"),
    ("cheque", "Cheque"),
    ("online", "Online"),
    ("credit", "Credit"),
]


class SaleOrder(models.Model):
    _name = "sale.order"
    _inherit = ["sale.order", "fms.audit.mixin"]

    fms_partner_role = fields.Selection(
        related="partner_id.commercial_partner_id.fms_partner_role",
        string="Dealer Type",
        store=True,
    )
    fms_buyer_type = fields.Selection(
        related="partner_id.commercial_partner_id.fms_buyer_type",
        string="Buyer Type",
        store=True,
    )
    fms_payment_mode = fields.Selection(
        selection=PAYMENT_MODES,
        string="Payment Mode",
        default="cash",
        tracking=True,
        help="How the dealer pays for this sale. Credit sales are followed up"
        " in the dealer ledger and the outstanding report.",
    )
    payment_status_summary = fields.Selection(
        selection=[
            ("no_invoice", "Not Invoiced Yet"),
            ("not_paid", "Not Paid"),
            ("partial", "Partially Paid"),
            ("paid", "Paid"),
        ],
        string="Payment Status",
        compute="_compute_payment_status_summary",
        store=True,
        help="Summarizes the payment status of this order's posted invoices."
        " This is derived directly from Accounting data, not a separately"
        " tracked field, so it always stays accurate.",
    )
    fms_amount_due = fields.Monetary(
        string="Amount Due", compute="_compute_payment_status_summary", store=True
    )
    fms_bag_count = fields.Integer(
        string="Total Bags", compute="_compute_fms_bag_count", store=True
    )

    @api.depends("invoice_ids.payment_state", "invoice_ids.state", "invoice_ids.amount_residual")
    def _compute_payment_status_summary(self):
        for order in self:
            invoices = order.invoice_ids.filtered(lambda m: m.state == "posted")
            customer_invoices = invoices.filtered(lambda m: m.move_type == "out_invoice")
            refunds = invoices.filtered(lambda m: m.move_type == "out_refund")
            order.fms_amount_due = sum(customer_invoices.mapped("amount_residual")) - sum(
                refunds.mapped("amount_residual")
            )
            if not customer_invoices:
                order.payment_status_summary = "no_invoice"
                continue
            states = set(customer_invoices.mapped("payment_state"))
            if states <= {"paid", "in_payment", "reversed"}:
                order.payment_status_summary = "paid"
            elif "partial" in states or (
                {"paid", "in_payment"} & states and "not_paid" in states
            ):
                order.payment_status_summary = "partial"
            else:
                order.payment_status_summary = "not_paid"

    @api.depends("order_line.bag_count")
    def _compute_fms_bag_count(self):
        for order in self:
            order.fms_bag_count = sum(order.order_line.mapped("bag_count"))

    @api.onchange("fms_payment_mode")
    def _onchange_fms_payment_mode(self):
        if self.fms_payment_mode and self.fms_payment_mode != "credit":
            immediate = self.env.ref("account.account_payment_term_immediate", raise_if_not_found=False)
            if immediate:
                self.payment_term_id = immediate
