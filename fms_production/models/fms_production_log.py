from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_SHIFTS = [
    ("morning", "Morning"),
    ("evening", "Evening"),
    ("night", "Night"),
]


class FmsProductionLog(models.Model):
    _name = "fms.production.log"
    _description = "Hourly/Shift Wheat Production Log"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "log_datetime desc, id desc"

    name = fields.Char(
        string="Log No.",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    production_id = fields.Many2one(
        "mrp.production",
        string="Manufacturing Order",
        required=True,
        tracking=True,
        index=True,
        ondelete="cascade",
        domain="[('state', 'in', ('confirmed', 'progress', 'to_close'))]",
    )
    log_datetime = fields.Datetime(
        string="Log Date & Time",
        default=fields.Datetime.now,
        required=True,
        tracking=True,
    )
    log_date = fields.Date(
        string="Date", compute="_compute_log_date", store=True, index=True
    )
    shift = fields.Selection(selection=_SHIFTS, string="Shift", tracking=True)
    machine_id = fields.Many2one(
        "maintenance.equipment",
        string="Machine",
        tracking=True,
        index="btree_not_null",
        help="The mill / machine this output was produced on.",
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Machine Operator",
        tracking=True,
        index="btree_not_null",
    )
    operator_id = fields.Many2one(
        "res.users",
        string="Recorded By",
        default=lambda self: self.env.user,
        tracking=True,
    )
    wheat_input_qty = fields.Float(
        string="Wheat Input (kg)", required=True, tracking=True
    )
    allowed_product_ids = fields.Many2many(
        "product.product", compute="_compute_allowed_product_ids"
    )
    output_line_ids = fields.One2many(
        "fms.production.log.line", "log_id", string="Output Produced", copy=True
    )
    total_output_qty = fields.Float(
        string="Total Output (kg)",
        compute="_compute_total_output_qty",
        store=True,
    )
    log_yield_percentage = fields.Float(
        string="Yield %",
        compute="_compute_total_output_qty",
        store=True,
        aggregator="avg",
        help="Total Output / Wheat Input for this log entry.",
    )
    wastage_qty = fields.Float(
        string="Wastage (kg)",
        compute="_compute_total_output_qty",
        store=True,
        help="Wheat input that did not come out as any product (dust, moisture loss).",
    )
    wastage_percentage = fields.Float(
        string="Wastage %",
        compute="_compute_total_output_qty",
        store=True,
        aggregator="avg",
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    notes = fields.Text(string="Notes")

    @api.depends("log_datetime")
    def _compute_log_date(self):
        for log in self:
            log.log_date = (
                fields.Datetime.context_timestamp(log, log.log_datetime).date()
                if log.log_datetime
                else False
            )

    @api.depends("production_id")
    def _compute_allowed_product_ids(self):
        for log in self:
            mo = log.production_id
            log.allowed_product_ids = mo.product_id | mo.move_byproduct_ids.product_id

    @api.depends("output_line_ids.quantity", "wheat_input_qty")
    def _compute_total_output_qty(self):
        for log in self:
            total_output = sum(log.output_line_ids.mapped("quantity"))
            wastage = max(log.wheat_input_qty - total_output, 0.0)
            log.total_output_qty = total_output
            log.wastage_qty = wastage
            if log.wheat_input_qty:
                log.log_yield_percentage = total_output / log.wheat_input_qty * 100.0
                log.wastage_percentage = wastage / log.wheat_input_qty * 100.0
            else:
                log.log_yield_percentage = 0.0
                log.wastage_percentage = 0.0

    @api.constrains("wheat_input_qty")
    def _check_wheat_input_qty(self):
        for log in self:
            if log.wheat_input_qty < 0:
                raise ValidationError(_("Wheat Input cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.production.log")
                    or _("New")
                )
        return super().create(vals_list)

    @api.onchange("production_id")
    def _onchange_production_id_prefill_lines(self):
        """Offer one output line per product the milling batch makes."""
        if self.production_id and not self.output_line_ids:
            self.output_line_ids = [
                (0, 0, {"product_id": product.id, "quantity": 0.0})
                for product in self.allowed_product_ids
            ]


class FmsProductionLogLine(models.Model):
    _name = "fms.production.log.line"
    _description = "Hourly Production Log Output Line"
    _order = "log_datetime desc, id"

    log_id = fields.Many2one(
        "fms.production.log", string="Production Log", required=True, ondelete="cascade"
    )
    product_id = fields.Many2one(
        "product.product",
        string="Product",
        required=True,
        domain=[("type", "=", "consu"), ("is_storable", "=", True)],
    )
    quantity = fields.Float(string="Quantity Produced (kg)", required=True)

    # Stored copies of the log's details, for the daily production report
    log_datetime = fields.Datetime(related="log_id.log_datetime", store=True)
    log_date = fields.Date(related="log_id.log_date", store=True, string="Date")
    production_id = fields.Many2one(related="log_id.production_id", store=True)
    shift = fields.Selection(related="log_id.shift", store=True)
    machine_id = fields.Many2one(related="log_id.machine_id", store=True)
    employee_id = fields.Many2one(related="log_id.employee_id", store=True)
    company_id = fields.Many2one(related="log_id.company_id", store=True)
    categ_id = fields.Many2one(related="product_id.categ_id", store=True, string="Product Category")

    @api.constrains("quantity")
    def _check_quantity(self):
        for line in self:
            if line.quantity < 0:
                raise ValidationError(_("Quantity Produced cannot be negative."))

    @api.constrains("product_id", "log_id")
    def _check_product_in_batch(self):
        for line in self:
            allowed = line.log_id.allowed_product_ids
            if allowed and line.product_id not in allowed:
                raise ValidationError(
                    _(
                        "%(product)s is not made by milling batch %(mo)s. Add it as a"
                        " by-product on the Manufacturing Order first.",
                        product=line.product_id.display_name,
                        mo=line.log_id.production_id.name,
                    )
                )
