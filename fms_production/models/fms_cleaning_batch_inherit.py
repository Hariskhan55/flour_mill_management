from odoo import fields, models


class FmsCleaningBatch(models.Model):
    _inherit = "fms.cleaning.batch"

    production_id = fields.Many2one(
        "mrp.production",
        string="Feeds Milling Batch",
        index="btree_not_null",
        tracking=True,
        domain="[('state', 'not in', ('done', 'cancel'))]",
        help="The Manufacturing Order (milling batch) this clean wheat goes into.",
    )
