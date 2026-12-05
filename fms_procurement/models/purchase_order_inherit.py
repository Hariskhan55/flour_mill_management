from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Payment states that count an advance payment as actually paid out.
_DONE_PAYMENT_STATES = ("in_process", "paid")


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "fms.audit.mixin"]

    supplier_type = fields.Selection(
        selection=[
            ("local", "Local Dealer"),
            ("punjab", "Punjab Wholesaler"),
            ("sindh", "Sindh Wholesaler"),
            ("government", "Government of Pakistan (Food Department)"),
        ],
        string="Supplier Type",
        tracking=True,
        index=True,
        help="Supplier classification for this wheat purchase.",
    )

    # Government quota
    release_order_number = fields.Char(string="Release Order Number", tracking=True)
    release_order_date = fields.Date(string="Release Order Date")
    godown_location = fields.Char(
        string="Government Godown",
        help="The Food Department godown the quota wheat is released from.",
    )
    quota_quantity = fields.Float(string="Quota Quantity")
    quota_fixed_rate = fields.Float(
        string="Fixed Quota Rate",
        tracking=True,
        help="Government fixed rate, per the unit selected next to it."
        " It is copied to the order lines as their unit price.",
    )
    quota_rate_uom_id = fields.Many2one(
        "uom.uom",
        string="Rate Per",
        default=lambda self: self.env.ref("fms_base.uom_maund", raise_if_not_found=False),
    )

    wheat_uom = fields.Selection(
        selection=[
            ("maund", "Maund"),
            ("kg", "Kg"),
            ("ton", "Ton"),
        ],
        string="Wheat UoM",
        default="kg",
    )

    # Expected quality agreed with the supplier; the actual quality of each
    # truck is recorded on its weighbridge entry.
    moisture_percentage = fields.Float(string="Moisture %")
    impurity_percentage = fields.Float(string="Impurity %")
    quality_grade = fields.Selection(
        selection=[
            ("a", "A"),
            ("b", "B"),
            ("c", "C"),
        ],
        string="Quality Grade",
    )

    # Payments
    fms_advance_payment_ids = fields.One2many(
        "account.payment", "fms_purchase_order_id", string="Advance Payments"
    )
    fms_advance_payment_count = fields.Integer(
        string="Advances", compute="_compute_fms_advance_payment_count"
    )
    advance_paid = fields.Monetary(
        string="Advance Paid",
        compute="_compute_advance_paid",
        store=True,
        help="Total of the confirmed advance payments made for this purchase.",
    )
    fms_payment_status = fields.Selection(
        selection=[
            ("not_billed", "Not Billed"),
            ("credit", "Credit"),
            ("partial", "Partial"),
            ("paid", "Paid"),
        ],
        string="Payment Status",
        compute="_compute_fms_payment_status",
        store=True,
        help="Read from the vendor bills of this purchase: Credit when nothing"
        " is paid yet, Partial when part is paid, Paid when fully paid.",
    )
    fms_amount_due = fields.Monetary(
        string="Amount Due", compute="_compute_fms_payment_status", store=True
    )

    @api.depends("fms_advance_payment_ids.state", "fms_advance_payment_ids.amount")
    def _compute_advance_paid(self):
        for order in self:
            payments = order.fms_advance_payment_ids.filtered(
                lambda p: p.state in _DONE_PAYMENT_STATES
            )
            order.advance_paid = sum(payments.mapped("amount"))

    @api.depends("fms_advance_payment_ids")
    def _compute_fms_advance_payment_count(self):
        for order in self:
            order.fms_advance_payment_count = len(order.fms_advance_payment_ids)

    @api.depends(
        "invoice_ids.state",
        "invoice_ids.payment_state",
        "invoice_ids.amount_residual",
    )
    def _compute_fms_payment_status(self):
        for order in self:
            bills = order.invoice_ids.filtered(
                lambda m: m.state == "posted" and m.move_type == "in_invoice"
            )
            refunds = order.invoice_ids.filtered(
                lambda m: m.state == "posted" and m.move_type == "in_refund"
            )
            order.fms_amount_due = sum(bills.mapped("amount_residual")) - sum(
                refunds.mapped("amount_residual")
            )
            if not bills:
                order.fms_payment_status = "not_billed"
                continue
            states = set(bills.mapped("payment_state"))
            if states <= {"paid", "in_payment", "reversed"}:
                order.fms_payment_status = "paid"
            elif states & {"partial", "paid", "in_payment"}:
                order.fms_payment_status = "partial"
            else:
                order.fms_payment_status = "credit"

    @api.onchange("partner_id")
    def _onchange_partner_id_fms_supplier_type(self):
        if self.partner_id:
            self.supplier_type = self.partner_id.dealer_type

    @api.onchange("quota_fixed_rate", "quota_rate_uom_id")
    def _onchange_quota_fixed_rate(self):
        if self.supplier_type == "government" and self.quota_fixed_rate:
            self._fms_apply_quota_rate()

    def _fms_apply_quota_rate(self):
        for order in self:
            if not order.quota_fixed_rate or not order.quota_rate_uom_id:
                continue
            for line in order.order_line.filtered(lambda l: l.product_id and not l.display_type):
                line_uom = line.product_uom_id or line.product_id.uom_id
                line.price_unit = order.quota_rate_uom_id._compute_price(
                    order.quota_fixed_rate, line_uom
                )

    def action_apply_quota_rate(self):
        for order in self:
            if order.state not in ("draft", "sent"):
                raise UserError(_("The quota rate can only be applied before the purchase is confirmed."))
            if not order.quota_fixed_rate:
                raise UserError(_("Enter the Fixed Quota Rate first."))
        self._fms_apply_quota_rate()

    def action_fms_register_advance(self):
        self.ensure_one()
        if self.state == "cancel":
            raise UserError(_("You cannot pay an advance on a cancelled purchase."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Advance Payment"),
            "res_model": "account.payment",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_payment_type": "outbound",
                "default_partner_type": "supplier",
                "default_partner_id": self.partner_id.commercial_partner_id.id,
                "default_amount": max(self.amount_total - self.advance_paid, 0.0),
                "default_currency_id": self.currency_id.id,
                "default_memo": _("Advance for %s", self.name),
                "default_fms_purchase_order_id": self.id,
                "default_move_journal_types": ("bank", "cash"),
            },
        }

    def action_fms_view_advances(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_account_payments_payable"
        )
        action["domain"] = [("fms_purchase_order_id", "=", self.id)]
        action["context"] = {
            "default_payment_type": "outbound",
            "default_partner_type": "supplier",
            "default_partner_id": self.partner_id.commercial_partner_id.id,
            "default_fms_purchase_order_id": self.id,
        }
        return action

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("partner_id") and "supplier_type" not in vals:
                partner = self.env["res.partner"].browse(vals["partner_id"])
                vals["supplier_type"] = partner.dealer_type
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("partner_id") and "supplier_type" not in vals:
            partner = self.env["res.partner"].browse(vals["partner_id"])
            vals = dict(vals, supplier_type=partner.dealer_type)
        return super().write(vals)
