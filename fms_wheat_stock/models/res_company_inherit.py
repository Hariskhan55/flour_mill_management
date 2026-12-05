from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    fms_wheat_min_qty = fields.Float(
        string="Minimum Wheat Stock (kg)",
        help="When the wheat in stock falls below this quantity, the owner"
        " gets a Low Wheat Stock alert. 0 switches the alert off.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    fms_wheat_min_qty = fields.Float(
        related="company_id.fms_wheat_min_qty", readonly=False
    )
