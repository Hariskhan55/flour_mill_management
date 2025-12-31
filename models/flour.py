from odoo import models, fields

class FlourProduct(models.Model):
    _name = 'flour.product'
    _description = 'Flour Product'

    name = fields.Char(string="Product Name", required=True)
    product_type = fields.Selection(
        [('wheat', 'Wheat'), ('maida', 'Maida'), ('bran', 'Bran')],
        string="Type",
        required=True
    )
    price = fields.Float(string="Price per KG")
    active = fields.Boolean(default=True)
