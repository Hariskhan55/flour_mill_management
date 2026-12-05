from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    weighbridge_entry_ids = fields.One2many(
        "fms.weighbridge.entry",
        "purchase_order_id",
        string="Weighbridge Entries",
    )
    weighbridge_entry_count = fields.Integer(
        string="Weighbridge Entries Count",
        compute="_compute_weighbridge_entry_count",
    )
    total_net_weight = fields.Float(
        string="Total Net Weight (kg)",
        compute="_compute_weighbridge_entry_count",
        help="Sum of net weight from all confirmed weighbridge entries linked to this order.",
    )

    @api.depends("weighbridge_entry_ids", "weighbridge_entry_ids.state", "weighbridge_entry_ids.net_weight_kg")
    def _compute_weighbridge_entry_count(self):
        for order in self:
            entries = order.weighbridge_entry_ids
            order.weighbridge_entry_count = len(entries)
            order.total_net_weight = sum(
                entries.filtered(lambda e: e.state == "confirmed").mapped("net_weight_kg")
            )

    def action_view_weighbridge_entries(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "fms_weighbridge.action_fms_weighbridge_entry"
        )
        action["domain"] = [("purchase_order_id", "=", self.id)]
        action["context"] = {
            "default_purchase_order_id": self.id,
            "search_default_purchase_order_id": self.id,
        }
        return action
