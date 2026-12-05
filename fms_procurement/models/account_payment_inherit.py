from odoo import fields, models


class AccountPayment(models.Model):
    _inherit = "account.payment"

    fms_purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Advance for Purchase",
        index="btree_not_null",
        copy=False,
        help="The wheat purchase this payment was paid in advance for.",
    )
