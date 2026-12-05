from odoo import fields, models
from odoo.tools import SQL


class FmsDealerOutstanding(models.Model):
    """What each dealer owes the mill (receivable) and what the mill owes
    each dealer (payable), with overdue ageing, read live from posted
    journal items -- there is no separate ledger to keep in sync."""

    _name = "fms.dealer.outstanding"
    _description = "Dealer Outstanding Balance & Ageing"
    _auto = False
    _order = "overdue_amount desc, receivable_amount desc"
    # Flush these fields before reading the view, so it sees unsaved changes.
    _depends = {
        "account.move.line": [
            "partner_id", "account_id", "company_id", "parent_state", "reconciled",
            "amount_residual", "date_maturity", "date",
        ],
        "res.partner": ["commercial_partner_id", "fms_partner_role"],
    }

    partner_id = fields.Many2one("res.partner", string="Dealer", readonly=True)
    fms_partner_role = fields.Selection(
        selection=[("supplier", "Supplier"), ("buyer", "Buyer"), ("both", "Both")],
        string="Dealer Type",
        readonly=True,
    )
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    currency_id = fields.Many2one("res.currency", string="Currency", readonly=True)
    receivable_amount = fields.Monetary(string="Dealer Owes Us", readonly=True)
    payable_amount = fields.Monetary(string="We Owe Dealer", readonly=True)
    net_amount = fields.Monetary(string="Net Balance", readonly=True)
    overdue_amount = fields.Monetary(string="Overdue", readonly=True)
    not_due_amount = fields.Monetary(string="Not Yet Due", readonly=True)
    due_1_30 = fields.Monetary(string="1-30 Days", readonly=True)
    due_31_60 = fields.Monetary(string="31-60 Days", readonly=True)
    due_61_90 = fields.Monetary(string="61-90 Days", readonly=True)
    due_90_plus = fields.Monetary(string="Over 90 Days", readonly=True)
    oldest_due_date = fields.Date(string="Oldest Due Date", readonly=True)

    @property
    def _table_query(self):
        return SQL(
            """
            SELECT
                row_number() OVER (ORDER BY p.id, aml.company_id) AS id,
                p.id AS partner_id,
                p.fms_partner_role AS fms_partner_role,
                aml.company_id AS company_id,
                c.currency_id AS currency_id,
                SUM(CASE WHEN acc.account_type = 'asset_receivable' THEN aml.amount_residual ELSE 0 END) AS receivable_amount,
                -SUM(CASE WHEN acc.account_type = 'liability_payable' THEN aml.amount_residual ELSE 0 END) AS payable_amount,
                SUM(aml.amount_residual) AS net_amount,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND COALESCE(aml.date_maturity, aml.date) < CURRENT_DATE
                         THEN aml.amount_residual ELSE 0 END) AS overdue_amount,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND COALESCE(aml.date_maturity, aml.date) >= CURRENT_DATE
                         THEN aml.amount_residual ELSE 0 END) AS not_due_amount,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND CURRENT_DATE - COALESCE(aml.date_maturity, aml.date) BETWEEN 1 AND 30
                         THEN aml.amount_residual ELSE 0 END) AS due_1_30,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND CURRENT_DATE - COALESCE(aml.date_maturity, aml.date) BETWEEN 31 AND 60
                         THEN aml.amount_residual ELSE 0 END) AS due_31_60,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND CURRENT_DATE - COALESCE(aml.date_maturity, aml.date) BETWEEN 61 AND 90
                         THEN aml.amount_residual ELSE 0 END) AS due_61_90,
                SUM(CASE WHEN acc.account_type = 'asset_receivable'
                          AND CURRENT_DATE - COALESCE(aml.date_maturity, aml.date) > 90
                         THEN aml.amount_residual ELSE 0 END) AS due_90_plus,
                MIN(CASE WHEN acc.account_type = 'asset_receivable' AND aml.amount_residual > 0
                         THEN COALESCE(aml.date_maturity, aml.date) END) AS oldest_due_date
            FROM account_move_line aml
            JOIN res_partner lp ON lp.id = aml.partner_id
            JOIN res_partner p ON p.id = COALESCE(lp.commercial_partner_id, lp.id)
            JOIN account_account acc ON acc.id = aml.account_id
            JOIN res_company c ON c.id = aml.company_id
            WHERE aml.parent_state = 'posted'
              AND acc.account_type IN ('asset_receivable', 'liability_payable')
              AND aml.reconciled IS NOT TRUE
              AND aml.amount_residual != 0
            GROUP BY p.id, p.fms_partner_role, aml.company_id, c.currency_id
            """
        )

    def action_open_ledger(self):
        self.ensure_one()
        wizard = self.env["fms.dealer.ledger.wizard"].create(
            {"partner_id": self.partner_id.id, "company_id": self.company_id.id}
        )
        return wizard.action_view()


class ResPartner(models.Model):
    _inherit = "res.partner"

    def action_fms_open_ledger(self):
        self.ensure_one()
        wizard = self.env["fms.dealer.ledger.wizard"].create({"partner_id": self.id})
        return wizard.action_view()
