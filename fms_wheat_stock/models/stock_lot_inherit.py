from odoo import fields, models


class StockLot(models.Model):
    _inherit = "stock.lot"

    purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Purchase Order",
        ondelete="set null",
        index=True,
    )
    weighbridge_entry_id = fields.Many2one(
        "fms.weighbridge.entry",
        string="Weighbridge Entry",
        ondelete="set null",
        index=True,
    )
    quality_grade = fields.Selection(
        selection=[("a", "A"), ("b", "B"), ("c", "C")],
        string="Quality Grade",
    )
    moisture_percentage = fields.Float(string="Moisture %")
    impurity_percentage = fields.Float(string="Impurity %")
