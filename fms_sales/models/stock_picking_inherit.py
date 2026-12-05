from odoo import api, fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    # Bilty (goods consignment note) for dispatches to dealers
    bilty_number = fields.Char(string="Bilty No.", copy=False, tracking=True)
    bilty_date = fields.Date(string="Bilty Date", copy=False)
    transporter_name = fields.Char(string="Transporter / Goods Company")
    bilty_vehicle_number = fields.Char(string="Vehicle Number")
    bilty_driver_name = fields.Char(string="Driver Name")
    bilty_driver_contact = fields.Char(string="Driver Contact")
    bilty_destination = fields.Char(string="Destination")
    freight_amount = fields.Monetary(
        string="Freight", currency_field="fms_currency_id"
    )
    freight_paid_by = fields.Selection(
        selection=[
            ("customer", "Dealer (To Pay)"),
            ("mill", "Mill (Paid)"),
        ],
        string="Freight Paid By",
        default="customer",
    )
    fms_currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", string="Currency"
    )
    fms_bag_count = fields.Integer(
        string="Total Bags", compute="_compute_fms_bag_count"
    )

    @api.depends("move_ids.sale_line_id.bag_count", "move_ids.product_uom_qty")
    def _compute_fms_bag_count(self):
        for picking in self:
            picking.fms_bag_count = sum(
                move.sale_line_id.bag_count for move in picking.move_ids if move.sale_line_id
            )

    def _fms_assign_bilty_number(self):
        for picking in self.filtered(
            lambda p: p.picking_type_code == "outgoing" and not p.bilty_number
        ):
            picking.write(
                {
                    "bilty_number": self.env["ir.sequence"].next_by_code("fms.bilty"),
                    "bilty_date": picking.bilty_date or fields.Date.context_today(picking),
                }
            )

    def _action_done(self):
        result = super()._action_done()
        self._fms_assign_bilty_number()
        return result

    def action_fms_print_bilty(self):
        self._fms_assign_bilty_number()
        return self.env.ref("fms_sales.action_report_fms_bilty").report_action(self)
