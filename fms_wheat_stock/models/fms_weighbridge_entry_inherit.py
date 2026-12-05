from odoo import _, fields, models
from odoo.exceptions import UserError

# XML IDs of records defined in data/
_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"
_GODOWN_LOCATION_XMLID = "fms_wheat_stock.stock_location_godown"


class FmsWeighbridgeEntry(models.Model):
    _inherit = "fms.weighbridge.entry"

    stock_lot_id = fields.Many2one(
        "stock.lot",
        string="Stock Lot",
        readonly=True,
        copy=False,
        help="Wheat stock lot created/updated from this weighbridge entry.",
    )

    def action_confirm(self):
        """Confirming the kanta weight also puts it on the purchase receipt
        (one-time entry), whenever the purchase already has an open receipt."""
        result = super().action_confirm()
        for rec in self.filtered(lambda r: r.state == "confirmed" and not r.stock_lot_id):
            if rec._fms_find_open_wheat_move():
                rec._fms_update_stock_receipt()
        return result

    def _fms_get_wheat_product(self):
        wheat_tmpl = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        if not wheat_tmpl:
            raise UserError(
                _("Wheat product not found. Make sure fms_wheat_stock data is loaded.")
            )
        return wheat_tmpl.product_variant_id

    def _fms_find_open_wheat_move(self):
        """Pending wheat move on an open receipt of the linked purchase."""
        self.ensure_one()
        po = self.purchase_order_id.sudo()
        wheat_product = self._fms_get_wheat_product()
        receipts = po.picking_ids.filtered(
            lambda p: p.picking_type_code == "incoming"
            and p.state not in ("done", "cancel")
        )
        moves = receipts.move_ids.filtered(
            lambda m: m.product_id == wheat_product and m.state not in ("done", "cancel")
        )
        return moves[:1]

    def action_update_stock_receipt(self):
        """Button: put this truck's net weight on the purchase receipt as its
        own wheat lot in the Godown, carrying the truck's quality data.

        Safe to call several times -- it reuses the same lot.
        """
        self.ensure_one()
        if self.state != "confirmed":
            raise UserError(_("Please confirm the weighbridge entry first."))
        if not self.net_weight:
            raise UserError(_("Net weight is zero. Cannot update stock receipt."))
        if not self._fms_find_open_wheat_move():
            po = self.purchase_order_id
            if not po.sudo().picking_ids.filtered(
                lambda p: p.picking_type_code == "incoming" and p.state not in ("done", "cancel")
            ):
                raise UserError(
                    _(
                        "No open incoming receipt found for Purchase Order %(po)s. "
                        "Please confirm the PO first so Odoo creates the receipt.",
                        po=po.name,
                    )
                )
            raise UserError(
                _(
                    "No pending Wheat move on the receipt of %(po)s. "
                    "Make sure the Purchase Order line uses the Wheat product.",
                    po=po.name,
                )
            )
        lot, move, qty = self._fms_update_stock_receipt()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Stock Receipt Updated"),
                "message": _(
                    "Lot %(lot)s put on receipt %(receipt)s with %(qty)s %(uom)s.",
                    lot=lot.name,
                    receipt=move.picking_id.name,
                    qty=round(qty, 2),
                    uom=move.product_uom.name,
                ),
                "type": "success",
                "sticky": False,
            },
        }

    def _fms_update_stock_receipt(self):
        """Create/refresh the lot and its receipt line.

        Runs as superuser: a Kanta Operator may weigh trucks without having
        Inventory rights, and only this controlled update touches stock.
        """
        self.ensure_one()
        self.check_access("write")
        rec = self.sudo()
        move = rec._fms_find_open_wheat_move()
        wheat_product = move.product_id
        receipt = move.picking_id
        kg = self.env.ref("uom.product_uom_kgm")
        qty = kg._compute_quantity(rec.net_weight_kg, move.product_uom, round=False)

        godown = self.env.ref(_GODOWN_LOCATION_XMLID, raise_if_not_found=False)
        dest_location = receipt.location_dest_id
        if godown and godown._child_of(receipt.location_dest_id):
            dest_location = godown

        quality = {
            "quality_grade": rec.quality_grade or rec.purchase_order_id.quality_grade or False,
            "moisture_percentage": rec.moisture_percentage or rec.purchase_order_id.moisture_percentage,
            "impurity_percentage": rec.impurity_percentage or rec.purchase_order_id.impurity_percentage,
        }
        lot = rec.stock_lot_id
        if not lot:
            lot = self.env["stock.lot"].sudo().create(
                {
                    "name": rec.name,
                    "product_id": wheat_product.id,
                    "company_id": rec.company_id.id,
                    "purchase_order_id": rec.purchase_order_id.id,
                    "weighbridge_entry_id": rec.id,
                    **quality,
                }
            )
            rec.stock_lot_id = lot
        else:
            lot.write(quality)

        move_line = move.move_line_ids.filtered(lambda ml: ml.lot_id == lot)
        line_vals = {
            "quantity": qty,
            "picked": True,
            "location_dest_id": dest_location.id,
        }
        if move_line:
            move_line[0].write(line_vals)
        else:
            # Drop the lot-less line Odoo pre-fills for the ordered quantity,
            # so only real weighed trucks end up on the receipt.
            move.move_line_ids.filtered(lambda ml: not ml.lot_id).unlink()
            self.env["stock.move.line"].sudo().create(
                {
                    "move_id": move.id,
                    "picking_id": receipt.id,
                    "product_id": wheat_product.id,
                    "product_uom_id": move.product_uom.id,
                    "lot_id": lot.id,
                    "location_id": receipt.location_id.id,
                    **line_vals,
                }
            )
        return lot, move, qty
