from odoo import _, api, fields, models
from odoo.exceptions import UserError

_PARTNER_ACCOUNT_TYPES = ("asset_receivable", "liability_payable")


class FmsReportWizardMixin(models.AbstractModel):
    """Date range + company, and the two ways of showing a report:
    on screen (HTML) and as a PDF."""

    _name = "fms.report.wizard.mixin"
    _description = "Flour Mill Report Wizard"
    _fms_report_xmlid = None

    company_id = fields.Many2one(
        "res.company", string="Company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(
        string="From",
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(month=1, day=1),
    )
    date_to = fields.Date(
        string="To", required=True, default=lambda self: fields.Date.context_today(self)
    )

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from > wizard.date_to:
                raise UserError(_("'From' must be before 'To'."))

    def _report(self, html=False):
        action = self.env.ref(self._fms_report_xmlid).report_action(self, config=False)
        if html:
            action["report_type"] = "qweb-html"
        return action

    def action_view(self):
        return self._report(html=True)

    def action_print(self):
        return self._report(html=False)

    def _base_line_domain(self):
        self.ensure_one()
        return [
            ("company_id", "=", self.company_id.id),
            ("parent_state", "=", "posted"),
        ]


class FmsDealerLedgerWizard(models.TransientModel):
    _name = "fms.dealer.ledger.wizard"
    _inherit = "fms.report.wizard.mixin"
    _description = "Dealer Ledger"
    _fms_report_xmlid = "fms_accounting.action_report_fms_dealer_ledger"

    partner_id = fields.Many2one("res.partner", string="Dealer", required=True)
    date_from = fields.Date(
        default=lambda self: fields.Date.context_today(self).replace(month=1, day=1)
    )

    def _ledger_domain(self):
        partner = self.partner_id.commercial_partner_id
        return self._base_line_domain() + [
            ("partner_id", "child_of", partner.id),
            ("account_type", "in", _PARTNER_ACCOUNT_TYPES),
        ]

    def get_ledger_data(self):
        """Opening balance, every posted entry in the period with a running
        balance, and the closing balance. Positive = the dealer owes the mill
        (Dr); negative = the mill owes the dealer (Cr)."""
        self.ensure_one()
        AML = self.env["account.move.line"]
        opening = AML._read_group(
            self._ledger_domain() + [("date", "<", self.date_from)],
            aggregates=["balance:sum"],
        )[0][0] or 0.0
        lines = AML.search(
            self._ledger_domain()
            + [("date", ">=", self.date_from), ("date", "<=", self.date_to)],
            order="date, move_name, id",
        )
        running = opening
        rows = []
        for line in lines:
            running += line.balance
            rows.append(
                {
                    "date": line.date,
                    "voucher": line.move_name,
                    "journal": line.journal_id.name,
                    "description": line.name or line.move_id.ref or "",
                    "reference": line.move_id.ref or "",
                    "debit": line.debit,
                    "credit": line.credit,
                    "balance": running,
                }
            )
        return {
            "opening": opening,
            "lines": rows,
            "total_debit": sum(r["debit"] for r in rows),
            "total_credit": sum(r["credit"] for r in rows),
            "closing": running,
        }


class FmsProfitLossWizard(models.TransientModel):
    _name = "fms.profit.loss.wizard"
    _inherit = "fms.report.wizard.mixin"
    _description = "Profit & Loss Statement"
    _fms_report_xmlid = "fms_accounting.action_report_fms_profit_loss"

    _SECTIONS = [
        ("revenue", "Revenue (Sales)", ("income",), -1),
        ("other_income", "Other Income", ("income_other",), -1),
        ("cost_of_sales", "Cost of Sales (Wheat, Packaging, Direct Costs)", ("expense_direct_cost",), 1),
        ("expenses", "Operating Expenses (Salaries, Electricity, Repairs, Kitchen...)", ("expense",), 1),
        ("depreciation", "Depreciation", ("expense_depreciation",), 1),
    ]

    def get_profit_loss_data(self):
        self.ensure_one()
        AML = self.env["account.move.line"]
        domain = self._base_line_domain() + [
            ("date", ">=", self.date_from),
            ("date", "<=", self.date_to),
        ]
        sections = {}
        for key, label, types, sign in self._SECTIONS:
            groups = AML._read_group(
                domain + [("account_type", "in", types)],
                groupby=["account_id"],
                aggregates=["balance:sum"],
            )
            accounts = sorted(
                (
                    {"code": account.code, "name": account.name, "amount": sign * balance}
                    for account, balance in groups
                    if balance
                ),
                key=lambda a: a["code"] or "",
            )
            sections[key] = {
                "label": label,
                "accounts": accounts,
                "total": sum(a["amount"] for a in accounts),
            }
        revenue = sections["revenue"]["total"] + sections["other_income"]["total"]
        gross_profit = sections["revenue"]["total"] - sections["cost_of_sales"]["total"]
        net_profit = (
            revenue
            - sections["cost_of_sales"]["total"]
            - sections["expenses"]["total"]
            - sections["depreciation"]["total"]
        )
        return {
            "sections": sections,
            "order": [s[0] for s in self._SECTIONS],
            "total_income": revenue,
            "gross_profit": gross_profit,
            "net_profit": net_profit,
        }


class FmsCashBookWizard(models.TransientModel):
    _name = "fms.cash.book.wizard"
    _inherit = "fms.report.wizard.mixin"
    _description = "Cash Book / Bank Book"
    _fms_report_xmlid = "fms_accounting.action_report_fms_cash_book"

    book_type = fields.Selection(
        selection=[("cash", "Cash Book"), ("bank", "Bank Book")],
        string="Book",
        required=True,
        default="cash",
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Journal",
        required=True,
        domain="[('type', '=', book_type), ('company_id', '=', company_id)]",
        compute="_compute_journal_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    date_from = fields.Date(
        default=lambda self: fields.Date.context_today(self).replace(day=1)
    )

    @api.depends("book_type", "company_id")
    def _compute_journal_id(self):
        for wizard in self:
            if wizard.journal_id.type != wizard.book_type:
                wizard.journal_id = self.env["account.journal"].search(
                    [("type", "=", wizard.book_type), ("company_id", "=", wizard.company_id.id)],
                    limit=1,
                )

    def get_book_data(self):
        """Receipts (Dr) and payments (Cr) on the journal's cash/bank
        account, with opening and running balance."""
        self.ensure_one()
        account = self.journal_id.default_account_id
        if not account:
            raise UserError(_("Journal %s has no cash/bank account.", self.journal_id.name))
        AML = self.env["account.move.line"]
        domain = self._base_line_domain() + [("account_id", "=", account.id)]
        opening = AML._read_group(
            domain + [("date", "<", self.date_from)], aggregates=["balance:sum"]
        )[0][0] or 0.0
        lines = AML.search(
            domain + [("date", ">=", self.date_from), ("date", "<=", self.date_to)],
            order="date, move_name, id",
        )
        running = opening
        rows = []
        for line in lines:
            running += line.balance
            rows.append(
                {
                    "date": line.date,
                    "voucher": line.move_name,
                    "partner": line.partner_id.display_name or "",
                    "description": line.name or line.move_id.ref or "",
                    "receipt": line.debit,
                    "payment": line.credit,
                    "balance": running,
                }
            )
        return {
            "account": account.display_name,
            "opening": opening,
            "lines": rows,
            "total_receipt": sum(r["receipt"] for r in rows),
            "total_payment": sum(r["payment"] for r in rows),
            "closing": running,
        }
