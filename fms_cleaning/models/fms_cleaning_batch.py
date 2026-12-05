from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

# XML IDs of records defined in fms_wheat_stock and this module
_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"
_GODOWN_LOCATION_XMLID = "fms_wheat_stock.stock_location_godown"
_CLEANING_AREA_LOCATION_XMLID = "fms_cleaning.stock_location_cleaning_area"


class FmsCleaningBatch(models.Model):
    _name = "fms.cleaning.batch"
    _description = "Wheat Washing & Cleaning Batch"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "batch_date desc, id desc"

    name = fields.Char(
        string="Batch No.",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    source_lot_id = fields.Many2one(
        "stock.lot",
        string="Wheat Stock Lot",
        required=True,
        tracking=True,
        index=True,
        domain=lambda self: [
            ("product_id.product_tmpl_id", "=", self._get_wheat_product_tmpl_id())
        ],
        help="The wheat lot (batch) being sent for washing and cleaning.",
    )
    purchase_order_id = fields.Many2one(
        related="source_lot_id.purchase_order_id",
        string="Purchase Order",
        store=True,
        readonly=True,
    )
    quality_grade = fields.Selection(
        related="source_lot_id.quality_grade",
        string="Quality Grade",
        store=True,
        readonly=True,
    )
    batch_date = fields.Datetime(
        string="Batch Date & Time",
        default=fields.Datetime.now,
        required=True,
        tracking=True,
    )
    operator_id = fields.Many2one(
        "res.users",
        string="Operator",
        default=lambda self: self.env.user,
        tracking=True,
    )
    source_location_id = fields.Many2one(
        "stock.location",
        string="Take Wheat From",
        domain="[('usage', '=', 'internal')]",
        help="Where the wheat lot is stored. Filled from the lot's current"
        " location; the Godown when the lot is not found in stock.",
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Unit",
        default=lambda self: self.env.ref("uom.product_uom_kgm"),
        readonly=True,
    )
    step_ids = fields.One2many(
        "fms.cleaning.step", "batch_id", string="Cleaning Process Log", copy=True
    )
    byproduct_line_ids = fields.One2many(
        "fms.cleaning.byproduct",
        "batch_id",
        string="By-products Recovered",
        copy=True,
        help="Useful material recovered during cleaning, e.g. Mamni or"
        " Refraction. It goes into stock; the rest of the wastage is a loss.",
    )
    byproduct_quantity = fields.Float(
        string="Total By-products", compute="_compute_wastage", store=True
    )
    net_loss_quantity = fields.Float(
        string="Net Loss", compute="_compute_wastage", store=True,
        help="Wastage minus the by-products recovered into stock.",
    )
    move_byproduct_ids = fields.Many2many(
        "stock.move",
        string="By-product Moves",
        readonly=True,
        copy=False,
    )
    input_quantity = fields.Float(
        string="Input Quantity (Sent for Washing)", required=True, tracking=True
    )
    output_quantity = fields.Float(
        string="Output Quantity (Clean Wheat)", required=True, tracking=True
    )
    wastage_quantity = fields.Float(
        string="Wastage Quantity",
        compute="_compute_wastage",
        store=True,
        tracking=True,
    )
    wastage_percentage = fields.Float(
        string="Wastage %",
        compute="_compute_wastage",
        store=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    move_in_id = fields.Many2one(
        "stock.move",
        string="Cleaning Area Transfer",
        readonly=True,
        copy=False,
        help="Stock move that transferred the input quantity from Godown to the Cleaning Area.",
    )
    move_loss_id = fields.Many2one(
        "stock.move",
        string="Wastage Loss Move",
        readonly=True,
        copy=False,
        help="Stock move that recorded the washing wastage as an inventory loss.",
    )
    notes = fields.Text(string="Notes")

    @api.model
    def _get_wheat_product_tmpl_id(self):
        product = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        return product.id if product else False

    @api.depends("input_quantity", "output_quantity", "byproduct_line_ids.quantity")
    def _compute_wastage(self):
        for rec in self:
            wastage = max(rec.input_quantity - rec.output_quantity, 0.0)
            byproducts = sum(rec.byproduct_line_ids.mapped("quantity"))
            rec.wastage_quantity = wastage
            rec.byproduct_quantity = byproducts
            rec.net_loss_quantity = max(wastage - byproducts, 0.0)
            rec.wastage_percentage = (
                (wastage / rec.input_quantity) * 100.0 if rec.input_quantity else 0.0
            )

    @api.onchange("source_lot_id")
    def _onchange_source_lot_id(self):
        if self.source_lot_id:
            self.source_location_id = self._get_lot_location()

    @api.constrains("input_quantity", "output_quantity")
    def _check_quantities(self):
        for rec in self:
            if rec.input_quantity < 0 or rec.output_quantity < 0:
                raise ValidationError(_("Quantities cannot be negative."))
            if rec.output_quantity > rec.input_quantity:
                raise ValidationError(
                    _("Output Quantity cannot be greater than Input Quantity.")
                )

    @api.constrains("byproduct_line_ids", "input_quantity", "output_quantity")
    def _check_byproducts(self):
        for rec in self:
            byproducts = sum(rec.byproduct_line_ids.mapped("quantity"))
            if byproducts - rec.wastage_quantity > 0.0001:
                raise ValidationError(
                    _(
                        "By-products recovered (%(byproducts)s) cannot be more than"
                        " the wastage (%(wastage)s).",
                        byproducts=byproducts,
                        wastage=rec.wastage_quantity,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.cleaning.batch")
                    or _("New")
                )
        return super().create(vals_list)

    # ---------------------------------------------------------------------
    # Stock helpers
    # ---------------------------------------------------------------------
    def _get_wheat_product(self):
        product_tmpl = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        if not product_tmpl:
            raise UserError(
                _("Wheat product not found. Make sure fms_wheat_stock data is loaded.")
            )
        return product_tmpl.product_variant_id

    def _get_lot_location(self):
        """Internal location holding most of the lot (excluding the Cleaning
        Area itself), else the Godown."""
        self.ensure_one()
        cleaning_area = self.env.ref(_CLEANING_AREA_LOCATION_XMLID, raise_if_not_found=False)
        if self.source_lot_id:
            quants = self.env["stock.quant"].search(
                [
                    ("lot_id", "=", self.source_lot_id.id),
                    ("location_id.usage", "=", "internal"),
                    ("quantity", ">", 0),
                ]
            )
            if cleaning_area:
                quants = quants.filtered(lambda q: q.location_id != cleaning_area)
            if quants:
                return quants.sorted("quantity", reverse=True)[0].location_id
        return self.env.ref(_GODOWN_LOCATION_XMLID, raise_if_not_found=False)

    def _get_byproduct_location(self):
        self.ensure_one()
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )
        return warehouse.lot_stock_id or self.env.ref("stock.stock_location_stock")

    def _get_godown_location(self):
        location = self.env.ref(_GODOWN_LOCATION_XMLID, raise_if_not_found=False)
        if not location:
            raise UserError(
                _("Godown location not found. Make sure fms_wheat_stock data is loaded.")
            )
        return location

    def _get_cleaning_area_location(self):
        location = self.env.ref(
            _CLEANING_AREA_LOCATION_XMLID, raise_if_not_found=False
        )
        if not location:
            raise UserError(
                _("Cleaning Area location not found. Make sure fms_cleaning data is loaded.")
            )
        return location

    def _get_inventory_loss_location(self):
        """Reuse the company's standard inventory-loss location, the same one
        Odoo's own Scrap feature uses, instead of creating a new one."""
        self.ensure_one()
        location = self.env["stock.location"].search(
            [("usage", "=", "inventory"), ("company_id", "=", self.company_id.id)],
            limit=1,
        )
        if not location:
            location = self.env["stock.location"].search(
                [("usage", "=", "inventory"), ("company_id", "=", False)], limit=1
            )
        if not location:
            raise UserError(
                _("No inventory-loss location found for company %s.")
                % self.company_id.name
            )
        return location

    def _create_and_complete_move(self, product, qty, location_id, location_dest_id, lot):
        """Create a stock.move with its move line, then mark it done.

        Note: 'picked' must be set via a separate write() AFTER creation --
        setting it directly inside the nested move_line_ids create command
        does not reliably stick (it gets recomputed back to False before
        _action_done() runs), even though it works fine for lines created
        directly on stock.move.line. This has been confirmed by testing
        against a live Odoo 19 instance.
        """
        move = self.env["stock.move"].create(
            {
                "company_id": self.company_id.id,
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": qty,
                "state": "draft",
                "location_id": location_id.id,
                "location_dest_id": location_dest_id.id,
                "origin": self.name,
                # This move has no picking, so Odoo's normal 'reference'
                # (derived from picking_id) would stay empty and break
                # automated inventory valuation's journal entry naming.
                # Marking it as an inventory-type move with an explicit
                # name gives it a valid reference, the same mechanism
                # Odoo itself uses for picking-less stock moves.
                "is_inventory": True,
                "inventory_name": self.name,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_id": product.uom_id.id,
                            "quantity": qty,
                            "location_id": location_id.id,
                            "location_dest_id": location_dest_id.id,
                            "lot_id": lot.id if lot else False,
                        },
                    )
                ],
            }
        )
        # Must be a separate write, done after the move (and its line) exist.
        move.move_line_ids.write({"picked": True})
        move._action_done()
        return move

    # ---------------------------------------------------------------------
    # Workflow actions
    # ---------------------------------------------------------------------
    def action_confirm(self):
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.input_quantity:
                raise UserError(_("Input Quantity must be greater than zero."))

            product = rec._get_wheat_product()
            source = rec.source_location_id or rec._get_lot_location() or rec._get_godown_location()
            cleaning_area = rec._get_cleaning_area_location()
            # Batch quantities are entered in kg; stock moves use the product's unit.
            kg = self.env.ref("uom.product_uom_kgm")

            # Move the full input quantity from the Godown to the Cleaning Area
            move_in = rec._create_and_complete_move(
                product,
                kg._compute_quantity(rec.input_quantity, product.uom_id),
                source,
                cleaning_area,
                rec.source_lot_id,
            )

            # The whole wastage leaves stock as a loss (dust, stones, water)...
            move_loss = False
            loss_location = rec._get_inventory_loss_location()
            if rec.wastage_quantity > 0:
                move_loss = rec._create_and_complete_move(
                    product,
                    kg._compute_quantity(rec.wastage_quantity, product.uom_id),
                    cleaning_area,
                    loss_location,
                    rec.source_lot_id,
                )

            # ...and whatever useful material was recovered from it (Mamni,
            # Refraction) comes back into stock as its own product, so the
            # net loss is wastage minus by-products.
            byproduct_moves = self.env["stock.move"]
            byproduct_location = rec._get_byproduct_location()
            for line in rec.byproduct_line_ids.filtered(lambda l: l.quantity > 0):
                byproduct_moves |= rec._create_and_complete_move(
                    line.product_id,
                    kg._compute_quantity(line.quantity, line.product_id.uom_id),
                    loss_location,
                    byproduct_location,
                    False,
                )

            rec.write(
                {
                    "source_location_id": source.id,
                    "move_in_id": move_in.id,
                    "move_loss_id": move_loss.id if move_loss else False,
                    "move_byproduct_ids": [(6, 0, byproduct_moves.ids)],
                    "state": "confirmed",
                }
            )

    def action_cancel(self):
        if any(rec.state == "confirmed" for rec in self):
            raise UserError(
                _("A confirmed cleaning batch has already moved stock and cannot be cancelled.")
            )
        self.write({"state": "cancelled"})

    def action_reset_draft(self):
        self.write({"state": "draft"})


class FmsCleaningStep(models.Model):
    _name = "fms.cleaning.step"
    _description = "Wheat Cleaning Process Step"
    _order = "start_datetime, id"

    batch_id = fields.Many2one(
        "fms.cleaning.batch", string="Cleaning Batch", required=True, ondelete="cascade"
    )
    step_type = fields.Selection(
        selection=[
            ("pre_cleaning", "Pre-Cleaning (Sieving / Stone Removal)"),
            ("washing", "Washing"),
            ("tempering", "Tempering / Conditioning"),
            ("second_cleaning", "Second Cleaning"),
            ("other", "Other"),
        ],
        string="Step",
        required=True,
        default="washing",
    )
    start_datetime = fields.Datetime(string="Start", default=fields.Datetime.now)
    end_datetime = fields.Datetime(string="End")
    duration_hours = fields.Float(
        string="Duration (Hours)", compute="_compute_duration_hours", store=True
    )
    water_used = fields.Float(string="Water Used (Litres)")
    moisture_before = fields.Float(string="Moisture Before %")
    moisture_after = fields.Float(string="Moisture After %")
    operator_id = fields.Many2one(
        "res.users", string="Operator", default=lambda self: self.env.user
    )
    notes = fields.Char(string="Notes")

    @api.depends("start_datetime", "end_datetime")
    def _compute_duration_hours(self):
        for step in self:
            if step.start_datetime and step.end_datetime:
                delta = step.end_datetime - step.start_datetime
                step.duration_hours = max(delta.total_seconds() / 3600.0, 0.0)
            else:
                step.duration_hours = 0.0

    @api.constrains("start_datetime", "end_datetime")
    def _check_dates(self):
        for step in self:
            if step.start_datetime and step.end_datetime and step.end_datetime < step.start_datetime:
                raise ValidationError(_("A cleaning step cannot end before it starts."))


class FmsCleaningByproduct(models.Model):
    _name = "fms.cleaning.byproduct"
    _description = "By-product Recovered During Cleaning"

    batch_id = fields.Many2one(
        "fms.cleaning.batch", string="Cleaning Batch", required=True, ondelete="cascade"
    )
    product_id = fields.Many2one(
        "product.product",
        string="By-product",
        required=True,
        domain=[("is_storable", "=", True), ("tracking", "=", "none")],
    )
    quantity = fields.Float(string="Quantity (kg)", required=True)

    @api.constrains("quantity")
    def _check_quantity(self):
        for line in self:
            if line.quantity < 0:
                raise ValidationError(_("By-product quantity cannot be negative."))
