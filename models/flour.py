from odoo import models, fields

class FlourProduct(models.Model):
    _name = 'flour.product'
    _description = 'Flour Product'


    name = fields.Char(string="Product Name", required=True)


    price = fields.Float(string="Price")



    weight = fields.Float(string="Weight")

