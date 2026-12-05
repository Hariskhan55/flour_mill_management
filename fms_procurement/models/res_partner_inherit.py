from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    dealer_type = fields.Selection(
        selection=[
            ("local", "Local Dealer"),
            ("punjab", "Punjab Wholesaler"),
            ("sindh", "Sindh Wholesaler"),
            ("government", "Government of Pakistan (Food Department)"),
        ],
        string="Supplier Type",
        help="Where this supplier's wheat comes from. Copied to each new wheat purchase.",
    )
