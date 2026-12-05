from odoo import fields, models


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    moisture_percentage = fields.Float(string="Moisture %")
