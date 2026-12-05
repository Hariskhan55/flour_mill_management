from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_CLEANING_AREA_XMLID = "fms_cleaning.stock_location_cleaning_area"
_FINISHED_GOODS_XMLID = "fms_production.stock_location_finished_goods"
_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"


class MrpProduction(models.Model):
    _name = "mrp.production"
    _inherit = ["mrp.production", "fms.audit.mixin"]

    production_log_ids = fields.One2many(
        "fms.production.log",
        "production_id",
        string="Hourly Production Logs",
    )
    production_log_count = fields.Integer(
        string="Production Log Count", compute="_compute_production_log_count"
    )
    cleaning_batch_ids = fields.One2many(
        "fms.cleaning.batch", "production_id", string="Cleaning Batches"
    )
    cleaning_batch_count = fields.Integer(compute="_compute_cleaning_batch_count")
    total_wheat_input_qty = fields.Float(
        string="Total Wheat Consumed",
        compute="_compute_yield",
        store=True,
        help="Total quantity from raw material (component) moves that are done.",
    )
    total_output_qty = fields.Float(
        string="Total Output Produced",
        compute="_compute_yield",
        store=True,
        help="Total quantity from finished product and byproduct moves that are done.",
    )
    yield_percentage = fields.Float(
        string="Yield %",
        compute="_compute_yield",
        store=True,
        aggregator="avg",
        help="Total Output Produced divided by Total Wheat Consumed, as a percentage.",
    )
    wastage_qty = fields.Float(
        string="Wastage",
        compute="_compute_yield",
        store=True,
        help="Wheat consumed that did not come out as any product.",
    )
    wastage_percentage = fields.Float(
        string="Wastage %", compute="_compute_yield", store=True, aggregator="avg"
    )
    logged_wheat_input_qty = fields.Float(
        string="Wheat Input (Logs)", compute="_compute_logged_qty"
    )
    logged_output_qty = fields.Float(
        string="Output (Logs)", compute="_compute_logged_qty"
    )

    @api.depends("production_log_ids")
    def _compute_production_log_count(self):
        for production in self:
            production.production_log_count = len(production.production_log_ids)

    @api.depends("cleaning_batch_ids")
    def _compute_cleaning_batch_count(self):
        for production in self:
            production.cleaning_batch_count = len(production.cleaning_batch_ids)

    @api.depends(
        "production_log_ids.wheat_input_qty", "production_log_ids.total_output_qty"
    )
    def _compute_logged_qty(self):
        for production in self:
            logs = production.production_log_ids
            production.logged_wheat_input_qty = sum(logs.mapped("wheat_input_qty"))
            production.logged_output_qty = sum(logs.mapped("total_output_qty"))

    @api.depends(
        "move_raw_ids.state",
        "move_raw_ids.quantity",
        "move_finished_ids.state",
        "move_finished_ids.quantity",
    )
    def _compute_yield(self):
        for production in self:
            # Quantities in each product's own unit (kg for all flour mill
            # products), so wheat and flour add up correctly.
            def done_qty(moves):
                return sum(
                    move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id)
                    for move in moves.filtered(lambda m: m.state == "done")
                )

            input_qty = done_qty(production.move_raw_ids)
            # move_finished_ids holds both the main product and the by-products.
            output_qty = done_qty(production.move_finished_ids)
            wastage = max(input_qty - output_qty, 0.0)
            production.total_wheat_input_qty = input_qty
            production.total_output_qty = output_qty
            production.wastage_qty = wastage
            production.yield_percentage = output_qty / input_qty * 100.0 if input_qty else 0.0
            production.wastage_percentage = wastage / input_qty * 100.0 if input_qty else 0.0

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------
    @api.model
    def _fms_configure_manufacturing_locations(self):
        """Point every warehouse's Manufacturing operation at the Cleaning
        Area (clean wheat in) and the Finished Goods Store (products out)."""
        cleaning_area = self.env.ref(_CLEANING_AREA_XMLID, raise_if_not_found=False)
        finished_goods = self.env.ref(_FINISHED_GOODS_XMLID, raise_if_not_found=False)
        if not cleaning_area or not finished_goods:
            return
        for warehouse in self.env["stock.warehouse"].search([]):
            picking_type = warehouse.manu_type_id
            if not picking_type:
                continue
            vals = {}
            if cleaning_area._child_of(warehouse.view_location_id):
                vals["default_location_src_id"] = cleaning_area.id
            if finished_goods._child_of(warehouse.view_location_id):
                vals["default_location_dest_id"] = finished_goods.id
            if vals:
                picking_type.write(vals)

    # ------------------------------------------------------------------
    # Production logs -> Manufacturing Order
    # ------------------------------------------------------------------
    def action_fms_apply_production_logs(self):
        """Put the quantities recorded in the hourly/shift logs on the order:
        wheat consumed and every product produced. Nothing is typed twice."""
        kg = self.env.ref("uom.product_uom_kgm")
        for production in self:
            if production.state not in ("confirmed", "progress", "to_close"):
                raise UserError(
                    _("Logs can only be applied to a confirmed, not yet finished order (%s).", production.name)
                )
            logs = production.production_log_ids
            if not logs:
                raise UserError(_("%s has no production logs yet.", production.name))

            produced = defaultdict(float)
            for line in logs.output_line_ids:
                produced[line.product_id] += line.quantity
            wheat_kg = sum(logs.mapped("wheat_input_qty"))
            main_kg = produced.get(production.product_id, 0.0)
            if not main_kg:
                raise UserError(
                    _("The logs of %(mo)s record no %(product)s.", mo=production.name,
                      product=production.product_id.display_name)
                )

            if production.product_tracking == "lot" and not production.lot_producing_ids:
                production.lot_producing_ids = production._fms_get_batch_lot(production.product_id)
            production.qty_producing = kg._compute_quantity(main_kg, production.product_uom_id)
            production._set_qty_producing()

            wheat = self.env.ref(_WHEAT_PRODUCT_XMLID).product_variant_id
            open_raw_moves = production.move_raw_ids.filtered(
                lambda m: m.state not in ("done", "cancel")
            )
            wheat_moves = open_raw_moves.filtered(lambda m: m.product_id == wheat)
            if wheat_kg and wheat_moves:
                # Logged wheat goes on the first wheat move; other components
                # keep the quantity Odoo computed from the Bill of Materials.
                wheat_moves[0]._set_quantity_done(
                    kg._compute_quantity(wheat_kg, wheat_moves[0].product_uom)
                )
                for extra in wheat_moves[1:]:
                    extra._set_quantity_done(0.0)
            open_raw_moves.picked = True

            for move in production.move_byproduct_ids.filtered(lambda m: m.state not in ("done", "cancel")):
                qty_kg = produced.get(move.product_id, 0.0)
                move._set_quantity_done(kg._compute_quantity(qty_kg, move.product_uom))
                move.picked = True
            production._fms_assign_byproduct_lots()
            production.message_post(
                body=_(
                    "Production logs applied: %(wheat)s kg wheat in, %(out)s kg out.",
                    wheat=round(wheat_kg, 2),
                    out=round(sum(produced.values()), 2),
                )
            )
        return True

    def _fms_assign_byproduct_lots(self):
        """Lot-tracked by-products get the milling batch's lot name, so they
        can be traced back to this order (and from it to the wheat trucks)."""
        for production in self:
            for move in production.move_byproduct_ids.filtered(
                lambda m: m.has_tracking == "lot" and m.state not in ("done", "cancel")
            ):
                lines = move.move_line_ids.filtered(lambda ml: not ml.lot_id and not ml.lot_name)
                if not lines:
                    continue
                lines.write({"lot_id": production._fms_get_batch_lot(move.product_id).id})

    def _fms_get_batch_lot(self, product):
        """The lot named after this milling batch for the given product."""
        self.ensure_one()
        Lot = self.env["stock.lot"]
        return Lot.search(
            [
                ("name", "=", self.name),
                ("product_id", "=", product.id),
                ("company_id", "in", (self.company_id.id, False)),
            ],
            limit=1,
        ) or Lot.create(
            {"name": self.name, "product_id": product.id, "company_id": self.company_id.id}
        )

    def _post_inventory(self, cancel_backorder=False):
        self._fms_assign_byproduct_lots()
        return super()._post_inventory(cancel_backorder=cancel_backorder)

    def action_view_production_logs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "fms_production.action_fms_production_log"
        )
        action["domain"] = [("production_id", "=", self.id)]
        action["context"] = {"default_production_id": self.id}
        return action

    def action_view_cleaning_batches(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "fms_cleaning.action_fms_cleaning_batch"
        )
        action["domain"] = [("production_id", "=", self.id)]
        action["context"] = {"default_production_id": self.id}
        return action
