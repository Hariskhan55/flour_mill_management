from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_BAG_UOM_XMLIDS = (
    "fms_base.uom_bag_10",
    "fms_base.uom_bag_20",
    "fms_base.uom_bag_50",
    "fms_base.uom_bag_100",
)


class FmsPackingOrder(models.Model):
    _name = "fms.packing.order"
    _description = "Finished Goods Packing Order"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Packing No.",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    date = fields.Datetime(
        string="Packing Date", default=fields.Datetime.now, required=True, tracking=True
    )
    product_id = fields.Many2one(
        "product.product",
        string="Product",
        required=True,
        tracking=True,
        domain="[('uom_ids', 'in', allowed_bag_uom_ids)]",
        help="The finished product being packed (Atta, Maida, Suji, Chokar...).",
    )
    allowed_bag_uom_ids = fields.Many2many(
        "uom.uom", compute="_compute_allowed_bag_uom_ids"
    )
    bag_uom_id = fields.Many2one(
        "uom.uom",
        string="Bag Size",
        required=True,
        tracking=True,
        domain="[('id', 'in', allowed_bag_uom_ids)]",
    )
    bag_count = fields.Integer(string="Number of Bags", required=True, tracking=True)
    quantity_kg = fields.Float(
        string="Quantity Packed (kg)", compute="_compute_quantity_kg", store=True
    )
    bardana_product_id = fields.Many2one(
        "product.product",
        string="Bardana (Empty Bag)",
        compute="_compute_bardana_product_id",
        store=True,
        readonly=False,
        domain="[('fms_bag_uom_id', '!=', False)]",
    )
    bag_cost = fields.Monetary(
        string="Bag Cost (per bag)",
        compute="_compute_bag_cost",
        store=True,
        readonly=False,
        help="Price of one empty bag; taken from the bardana product's cost.",
    )
    other_cost_per_bag = fields.Monetary(
        string="Stitching / Labour (per bag)",
        help="Other packing cost per bag, e.g. thread, stitching, packing labour.",
    )
    cost_per_bag = fields.Monetary(
        string="Packaging Cost per Bag", compute="_compute_costs", store=True
    )
    total_packaging_cost = fields.Monetary(
        string="Total Packaging Cost", compute="_compute_costs", store=True
    )
    packaging_cost_per_kg = fields.Float(
        string="Packaging Cost per kg",
        compute="_compute_costs",
        store=True,
        digits=(16, 4),
    )
    employee_id = fields.Many2one("hr.employee", string="Packed By")
    bardana_move_id = fields.Many2one(
        "stock.move", string="Bardana Stock Move", readonly=True, copy=False
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("done", "Packed"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )
    currency_id = fields.Many2one(
        "res.currency", default=lambda self: self.env.company.currency_id
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    notes = fields.Text(string="Notes")

    @api.depends_context("uid")
    def _compute_allowed_bag_uom_ids(self):
        bag_uoms = self.env["uom.uom"]
        for xmlid in _BAG_UOM_XMLIDS:
            bag_uoms |= self.env.ref(xmlid, raise_if_not_found=False) or self.env["uom.uom"]
        for order in self:
            order.allowed_bag_uom_ids = bag_uoms

    @api.depends("bag_uom_id", "bag_count")
    def _compute_quantity_kg(self):
        kg = self.env.ref("uom.product_uom_kgm")
        for order in self:
            order.quantity_kg = (
                order.bag_uom_id._compute_quantity(order.bag_count, kg, round=False)
                if order.bag_uom_id
                else 0.0
            )

    @api.depends("bag_uom_id")
    def _compute_bardana_product_id(self):
        for order in self:
            if order.bag_uom_id:
                order.bardana_product_id = self.env["product.product"].search(
                    [("fms_bag_uom_id", "=", order.bag_uom_id.id)], limit=1
                )
            else:
                order.bardana_product_id = False

    @api.depends("bardana_product_id")
    def _compute_bag_cost(self):
        for order in self:
            order.bag_cost = order.bardana_product_id.standard_price

    @api.depends("bag_cost", "other_cost_per_bag", "bag_count", "quantity_kg")
    def _compute_costs(self):
        for order in self:
            per_bag = order.bag_cost + order.other_cost_per_bag
            total = per_bag * order.bag_count
            order.cost_per_bag = per_bag
            order.total_packaging_cost = total
            order.packaging_cost_per_kg = total / order.quantity_kg if order.quantity_kg else 0.0

    @api.constrains("bag_count", "bag_cost", "other_cost_per_bag")
    def _check_values(self):
        for order in self:
            if order.bag_count <= 0:
                raise ValidationError(_("Number of Bags must be greater than zero."))
            if order.bag_cost < 0 or order.other_cost_per_bag < 0:
                raise ValidationError(_("Packaging costs cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.packing.order") or _("New")
                )
        return super().create(vals_list)

    def _get_stock_location(self):
        self.ensure_one()
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )
        if not warehouse:
            raise UserError(_("No warehouse found for company %s.", self.company_id.name))
        return warehouse.lot_stock_id

    def action_done(self):
        for order in self:
            if order.state != "draft":
                continue
            if not order.bardana_product_id:
                raise UserError(
                    _("No bardana (empty bag) product is set up for %s.", order.bag_uom_id.name)
                )
            stock_location = order._get_stock_location()
            available_kg = order.product_id.with_context(
                location=stock_location.id
            ).qty_available
            kg = self.env.ref("uom.product_uom_kgm")
            available_kg = order.product_id.uom_id._compute_quantity(available_kg, kg)
            if available_kg + 0.0001 < order.quantity_kg:
                raise UserError(
                    _(
                        "Only %(available)s kg of %(product)s is in stock; %(needed)s kg"
                        " is needed for %(bags)s bags.",
                        available=round(available_kg, 2),
                        product=order.product_id.display_name,
                        needed=order.quantity_kg,
                        bags=order.bag_count,
                    )
                )
            bardana = order.bardana_product_id
            consume_location = bardana.with_company(order.company_id).property_stock_production
            move = self.env["stock.move"].create(
                {
                    "company_id": order.company_id.id,
                    "product_id": bardana.id,
                    "product_uom": bardana.uom_id.id,
                    "product_uom_qty": order.bag_count,
                    "location_id": stock_location.id,
                    "location_dest_id": consume_location.id,
                    "origin": order.name,
                    "is_inventory": True,
                    "inventory_name": order.name,
                }
            )
            move._action_confirm()
            move._action_assign()
            move._set_quantity_done(order.bag_count)
            move.picked = True
            move._action_done()
            order.write({"state": "done", "bardana_move_id": move.id})

    def action_cancel(self):
        if any(order.state == "done" for order in self):
            raise UserError(_("A packed order has already used bardana from stock and cannot be cancelled."))
        self.write({"state": "cancelled"})

    def action_reset_draft(self):
        self.filtered(lambda o: o.state == "cancelled").write({"state": "draft"})
