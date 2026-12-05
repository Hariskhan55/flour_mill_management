import math

from odoo import api, fields, models

BAG_SIZE_KG = {
    "10": 10.0,
    "20": 20.0,
    "50": 50.0,
    "100": 100.0,
}
_BAG_UOM_SIZES = {
    "fms_base.uom_bag_10": "10",
    "fms_base.uom_bag_20": "20",
    "fms_base.uom_bag_50": "50",
    "fms_base.uom_bag_100": "100",
}


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    bag_size = fields.Selection(
        selection=[
            ("10", "10 Kg Bag"),
            ("20", "20 Kg Bag"),
            ("50", "50 Kg Bag"),
            ("100", "100 Kg Bag"),
            ("loose", "Loose / Bulk"),
        ],
        string="Bag Size",
        compute="_compute_bag_size",
        store=True,
        readonly=False,
    )
    bag_count = fields.Integer(
        string="Number of Bags",
        compute="_compute_bag_count",
        store=True,
        readonly=False,
    )

    def _fms_uom_bag_size(self):
        self.ensure_one()
        for xmlid, size in _BAG_UOM_SIZES.items():
            uom = self.env.ref(xmlid, raise_if_not_found=False)
            if uom and self.product_uom_id == uom:
                return size
        return False

    @api.depends("product_uom_id")
    def _compute_bag_size(self):
        for line in self:
            size = line._fms_uom_bag_size()
            if size:
                line.bag_size = size
            elif not line.bag_size:
                line.bag_size = False

    @api.depends("bag_size", "product_uom_qty", "product_uom_id")
    def _compute_bag_count(self):
        kg = self.env.ref("uom.product_uom_kgm")
        for line in self:
            if line._fms_uom_bag_size():
                # Sold directly in bags: the quantity is the number of bags.
                line.bag_count = int(math.ceil(line.product_uom_qty))
                continue
            size_kg = BAG_SIZE_KG.get(line.bag_size)
            if size_kg and line.product_uom_qty and line.product_uom_id:
                qty_kg = line.product_uom_id._compute_quantity(
                    line.product_uom_qty, kg, raise_if_failure=False
                )
                line.bag_count = int(math.ceil(qty_kg / size_kg))
            else:
                line.bag_count = line.bag_count or 0
