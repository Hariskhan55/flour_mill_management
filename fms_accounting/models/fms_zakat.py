from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_ZAKAT_EXPENSE_CODE = "FMS6901"
_ZAKAT_EXPENSE_NAME = "Zakat Expense"


class FmsZakat(models.Model):
    """Yearly Zakat record: zakatable assets and liabilities read from the
    books on the valuation date, Zakat due at the chosen rate, and the
    payment posted to Accounting.

    The figures are a starting point for the owner and a scholar/accountant
    to review; every amount can be adjusted before the record is confirmed.
    """

    _name = "fms.zakat"
    _description = "Zakat Record"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "valuation_date desc, id desc"

    name = fields.Char(string="Zakat Year", required=True, tracking=True,
                       help="For example: Zakat 1448 AH")
    valuation_date = fields.Date(
        string="Valuation Date", required=True, default=fields.Date.context_today, tracking=True
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")

    # Zakatable assets
    cash_bank_amount = fields.Monetary(string="Cash & Bank Balances", tracking=True)
    receivable_amount = fields.Monetary(string="Receivables (Dealers Owe)", tracking=True)
    inventory_amount = fields.Monetary(
        string="Stock (Wheat, Finished Goods, Bardana)", tracking=True
    )
    other_assets_amount = fields.Monetary(
        string="Other Zakatable Assets", tracking=True,
        help="Gold, silver, investments or other assets to include.",
    )
    # Deductible liabilities
    payable_amount = fields.Monetary(string="Payables (We Owe Dealers)", tracking=True)
    other_liabilities_amount = fields.Monetary(
        string="Other Short-term Liabilities", tracking=True
    )

    zakatable_amount = fields.Monetary(
        string="Net Zakatable Wealth", compute="_compute_zakat", store=True
    )
    nisab_amount = fields.Monetary(
        string="Nisab Threshold", tracking=True,
        help="Zakat is due only when net wealth is at or above the Nisab.",
    )
    rate = fields.Float(string="Zakat Rate %", default=2.5, tracking=True)
    zakat_amount = fields.Monetary(string="Zakat Due", compute="_compute_zakat", store=True)
    paid_amount = fields.Monetary(string="Zakat Paid", compute="_compute_paid", store=True)
    move_ids = fields.Many2many("account.move", string="Zakat Payments", readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("paid", "Paid"),
        ],
        default="draft",
        tracking=True,
        copy=False,
    )
    notes = fields.Text(string="Notes")

    @api.depends(
        "cash_bank_amount", "receivable_amount", "inventory_amount", "other_assets_amount",
        "payable_amount", "other_liabilities_amount", "nisab_amount", "rate",
    )
    def _compute_zakat(self):
        for rec in self:
            net = (
                rec.cash_bank_amount + rec.receivable_amount + rec.inventory_amount
                + rec.other_assets_amount - rec.payable_amount - rec.other_liabilities_amount
            )
            rec.zakatable_amount = net
            due = net >= (rec.nisab_amount or 0.0) and net > 0
            rec.zakat_amount = rec.currency_id.round(net * rec.rate / 100.0) if due else 0.0

    @api.depends("move_ids.state", "move_ids.amount_total")
    def _compute_paid(self):
        for rec in self:
            rec.paid_amount = sum(rec.move_ids.filtered(lambda m: m.state == "posted").mapped("amount_total"))

    @api.constrains("rate")
    def _check_rate(self):
        for rec in self:
            if rec.rate < 0 or rec.rate > 100:
                raise ValidationError(_("The Zakat rate must be between 0 and 100."))

    def _balance_for(self, account_types):
        self.ensure_one()
        result = self.env["account.move.line"]._read_group(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("date", "<=", self.valuation_date),
                ("account_type", "in", account_types),
            ],
            aggregates=["balance:sum"],
        )
        return result[0][0] if result else 0.0

    def action_compute_from_books(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Only a draft Zakat record can be recomputed."))
            quants = self.env["stock.quant"].search(
                [("company_id", "=", rec.company_id.id), ("location_id.usage", "=", "internal")]
            )
            rec.write(
                {
                    "cash_bank_amount": rec._balance_for(["asset_cash"]),
                    "receivable_amount": rec._balance_for(["asset_receivable"]),
                    "payable_amount": -rec._balance_for(["liability_payable"]),
                    "inventory_amount": sum(quants.sudo().mapped("value")),
                }
            )

    def action_confirm(self):
        self.filtered(lambda r: r.state == "draft").write({"state": "confirmed"})

    def action_reset_draft(self):
        for rec in self:
            if rec.move_ids.filtered(lambda m: m.state == "posted"):
                raise UserError(_("Cancel the posted Zakat payment first."))
        self.write({"state": "draft"})

    def action_pay(self):
        """Post the Zakat payment: Zakat Expense against the cash/bank journal."""
        self.ensure_one()
        if self.state == "draft":
            raise UserError(_("Confirm the Zakat record first."))
        amount = self.zakat_amount - self.paid_amount
        if amount <= 0:
            raise UserError(_("There is no Zakat left to pay."))
        journal = self.env["account.journal"].search(
            [("company_id", "=", self.company_id.id), ("type", "in", ("cash", "bank"))],
            order="type, sequence",
            limit=1,
        )
        if not journal or not journal.default_account_id:
            raise UserError(_("Create a Cash or Bank journal first."))
        expense = self.env["account.account"].search(
            [("code", "=", _ZAKAT_EXPENSE_CODE), ("company_ids", "in", self.company_id.id)],
            limit=1,
        ) or self.env["account.account"].create(
            {
                "code": _ZAKAT_EXPENSE_CODE,
                "name": _ZAKAT_EXPENSE_NAME,
                "account_type": "expense",
                "company_ids": [(6, 0, [self.company_id.id])],
            }
        )
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": fields.Date.context_today(self),
                "ref": self.name,
                "company_id": self.company_id.id,
                "line_ids": [
                    (0, 0, {"name": self.name, "account_id": expense.id, "debit": amount, "credit": 0.0}),
                    (0, 0, {"name": self.name, "account_id": journal.default_account_id.id, "debit": 0.0, "credit": amount}),
                ],
            }
        )
        move.action_post()
        self.write({"move_ids": [(4, move.id)]})
        if self.currency_id.compare_amounts(self.paid_amount, self.zakat_amount) >= 0:
            self.state = "paid"
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": move.id,
            "view_mode": "form",
        }
