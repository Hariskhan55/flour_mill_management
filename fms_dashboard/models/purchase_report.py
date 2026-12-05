from odoo import fields, models
from odoo.tools import SQL


class PurchaseReport(models.Model):
    _inherit = "purchase.report"

    supplier_type = fields.Selection(
        selection=[
            ("local", "Local Dealer"),
            ("punjab", "Punjab Wholesaler"),
            ("sindh", "Sindh Wholesaler"),
            ("government", "Government of Pakistan (Food Department)"),
        ],
        string="Supplier Type",
        readonly=True,
    )
    market_type = fields.Selection(
        selection=[
            ("government", "Government Quota"),
            ("open", "Open Market"),
        ],
        string="Market",
        readonly=True,
    )

    def _select(self) -> SQL:
        return SQL(
            "%s, po.supplier_type AS supplier_type,"
            " CASE WHEN po.supplier_type = 'government' THEN 'government' ELSE 'open' END AS market_type",
            super()._select(),
        )

    def _group_by(self) -> SQL:
        return SQL("%s, po.supplier_type", super()._group_by())
