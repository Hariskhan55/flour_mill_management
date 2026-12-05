from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class FmsWeighbridgeEntry(models.Model):
    _name = "fms.weighbridge.entry"
    _description = "Wheat Vehicle Weighbridge (Kanta) Entry"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "entry_date desc, id desc"

    name = fields.Char(
        string="Slip No.",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Purchase Order",
        required=True,
        tracking=True,
        ondelete="cascade",
        index=True,
        domain="[('state', 'in', ('draft', 'sent', 'to approve', 'purchase'))]",
    )
    partner_id = fields.Many2one(
        related="purchase_order_id.partner_id",
        string="Supplier",
        store=True,
        readonly=True,
    )
    supplier_type = fields.Selection(
        related="purchase_order_id.supplier_type",
        store=True,
        readonly=True,
    )
    vehicle_number = fields.Char(string="Vehicle Number", required=True, tracking=True)
    driver_name = fields.Char(string="Driver Name")
    driver_contact = fields.Char(string="Driver Contact")
    driver_cnic = fields.Char(string="Driver CNIC")
    operator_id = fields.Many2one(
        "res.users",
        string="Kanta Operator",
        default=lambda self: self.env.user,
        tracking=True,
    )
    entry_date = fields.Datetime(
        string="Arrival Weighing (Gross)",
        default=fields.Datetime.now,
        required=True,
        tracking=True,
        help="Date and time the loaded vehicle was weighed on arrival.",
    )
    tare_date = fields.Datetime(
        string="Departure Weighing (Tare)",
        tracking=True,
        help="Date and time the empty vehicle was weighed on departure.",
    )
    weight_uom_id = fields.Many2one(
        "uom.uom",
        string="Unit",
        required=True,
        default=lambda self: self.env.ref("uom.product_uom_kgm"),
        domain=lambda self: self._domain_weight_uom(),
    )
    gross_weight = fields.Float(string="Gross Weight", required=True, tracking=True)
    tare_weight = fields.Float(string="Tare Weight", tracking=True)
    deduction_weight = fields.Float(
        string="Deduction",
        tracking=True,
        help="Weight to deduct besides the vehicle itself, for example empty"
        " bags (bardana) or an agreed moisture cut. Leave 0 if none.",
    )
    net_weight = fields.Float(
        string="Net Weight",
        compute="_compute_net_weight",
        store=True,
        tracking=True,
    )
    net_weight_kg = fields.Float(
        string="Net Weight (kg)",
        compute="_compute_net_weight",
        store=True,
    )
    bag_count = fields.Integer(string="Number of Bags")

    # Quality check of this truck (Step 4 of the business process)
    moisture_percentage = fields.Float(string="Moisture %", tracking=True)
    impurity_percentage = fields.Float(string="Impurity %", tracking=True)
    quality_grade = fields.Selection(
        selection=[("a", "A"), ("b", "B"), ("c", "C")],
        string="Quality Grade",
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
    notes = fields.Text(string="Notes")

    @api.model
    def _domain_weight_uom(self):
        kg = self.env.ref("uom.product_uom_kgm", raise_if_not_found=False)
        if not kg:
            return []
        return ["|", ("id", "=", kg.id), ("relative_uom_id", "=", kg.id)]

    @api.depends("gross_weight", "tare_weight", "deduction_weight", "weight_uom_id")
    def _compute_net_weight(self):
        kg = self.env.ref("uom.product_uom_kgm")
        for rec in self:
            net = max(rec.gross_weight - rec.tare_weight - rec.deduction_weight, 0.0)
            rec.net_weight = net
            rec.net_weight_kg = (
                rec.weight_uom_id._compute_quantity(net, kg, round=False)
                if rec.weight_uom_id
                else net
            )

    @api.constrains("gross_weight", "tare_weight", "deduction_weight")
    def _check_weights(self):
        for rec in self:
            if rec.gross_weight < 0 or rec.tare_weight < 0 or rec.deduction_weight < 0:
                raise ValidationError(_("Weights cannot be negative."))
            if rec.gross_weight and rec.tare_weight and rec.gross_weight < rec.tare_weight:
                raise ValidationError(
                    _("Gross Weight cannot be less than Tare Weight.")
                )

    @api.onchange("purchase_order_id")
    def _onchange_purchase_order_id_quality(self):
        po = self.purchase_order_id
        if po:
            self.moisture_percentage = self.moisture_percentage or po.moisture_percentage
            self.impurity_percentage = self.impurity_percentage or po.impurity_percentage
            self.quality_grade = self.quality_grade or po.quality_grade

    @api.onchange("tare_weight")
    def _onchange_tare_weight(self):
        if self.tare_weight and not self.tare_date:
            self.tare_date = fields.Datetime.now()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.weighbridge.entry")
                    or _("New")
                )
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state != "draft":
                continue
            if not rec.gross_weight or not rec.tare_weight:
                raise UserError(
                    _("Enter both the Gross and the Tare weight before confirming %s.", rec.name)
                )
            vals = {"state": "confirmed"}
            if not rec.tare_date:
                vals["tare_date"] = fields.Datetime.now()
            rec.write(vals)

    def action_cancel(self):
        self.write({"state": "cancelled"})

    def action_reset_draft(self):
        self.write({"state": "draft"})
