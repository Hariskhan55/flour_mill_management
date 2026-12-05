from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    fms_bag_uom_id = fields.Many2one(
        "uom.uom",
        string="Bardana for Bag Size",
        help="Set on an empty-bag (bardana) product: the bag size it is used for."
        " Packing Orders take this bag out of stock for every bag packed.",
    )
