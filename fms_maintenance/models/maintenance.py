from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_REPAIR_EXPENSE_XMLID = "fms_accounting.expense_category_machinery_repair"


class MaintenanceRequest(models.Model):
    _name = "maintenance.request"
    _inherit = ["maintenance.request", "fms.audit.mixin"]

    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", string="Currency"
    )
    parts_cost = fields.Monetary(string="Parts Cost", tracking=True)
    labour_cost = fields.Monetary(string="Labour / Mechanic Cost", tracking=True)
    repair_cost = fields.Monetary(
        string="Total Repair Cost", compute="_compute_repair_cost", store=True
    )
    downtime_start = fields.Datetime(
        string="Machine Stopped", tracking=True,
        help="When the machine stopped working.",
    )
    downtime_end = fields.Datetime(
        string="Machine Restarted", tracking=True,
        help="When the machine was working again.",
    )
    downtime_hours = fields.Float(
        string="Downtime (Hours)", compute="_compute_downtime_hours", store=True
    )
    fms_expense_id = fields.Many2one(
        "hr.expense", string="Repair Expense", readonly=True, copy=False
    )

    @api.depends("parts_cost", "labour_cost")
    def _compute_repair_cost(self):
        for request in self:
            request.repair_cost = request.parts_cost + request.labour_cost

    @api.depends("downtime_start", "downtime_end")
    def _compute_downtime_hours(self):
        for request in self:
            if request.downtime_start and request.downtime_end:
                delta = request.downtime_end - request.downtime_start
                request.downtime_hours = max(delta.total_seconds() / 3600.0, 0.0)
            else:
                request.downtime_hours = 0.0

    @api.constrains("downtime_start", "downtime_end", "parts_cost", "labour_cost")
    def _check_fms_values(self):
        for request in self:
            if (
                request.downtime_start
                and request.downtime_end
                and request.downtime_end < request.downtime_start
            ):
                raise ValidationError(_("The machine cannot restart before it stopped."))
            if request.parts_cost < 0 or request.labour_cost < 0:
                raise ValidationError(_("Repair costs cannot be negative."))

    def action_fms_create_expense(self):
        """Send the repair cost to Expenses (Machine Repair), so it is paid
        and posted to Accounting like any other mill expense."""
        self.ensure_one()
        if self.fms_expense_id:
            raise UserError(_("An expense already exists for this repair."))
        if not self.repair_cost:
            raise UserError(_("Enter the parts and/or labour cost first."))
        employee = self.env.user.employee_id or self.env["hr.employee"].search(
            [("company_id", "=", self.company_id.id)], limit=1
        )
        if not employee:
            raise UserError(_("Create an employee for your user to record expenses."))
        category = self.env.ref(_REPAIR_EXPENSE_XMLID, raise_if_not_found=False)
        expense = self.env["hr.expense"].create(
            {
                "name": _("Repair: %(machine)s - %(subject)s", machine=self.equipment_id.name or "", subject=self.name),
                "product_id": category.product_variant_id.id if category else False,
                "total_amount_currency": self.repair_cost,
                "employee_id": employee.id,
                "date": self.close_date or fields.Date.context_today(self),
                "payment_mode": "company_account",
                "company_id": self.company_id.id,
            }
        )
        self.fms_expense_id = expense
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.expense",
            "res_id": expense.id,
            "view_mode": "form",
        }


class MaintenanceEquipment(models.Model):
    _inherit = "maintenance.equipment"

    currency_id = fields.Many2one(
        "res.currency", related="company_id.currency_id", string="Currency"
    )
    fms_repair_count = fields.Integer(string="Repairs", compute="_compute_fms_costs")
    fms_repair_cost = fields.Monetary(string="Total Repair Cost", compute="_compute_fms_costs")
    fms_downtime_hours = fields.Float(string="Total Downtime (Hours)", compute="_compute_fms_costs")
    fms_output_kg = fields.Float(string="Output Produced (kg)", compute="_compute_fms_costs")
    fms_cost_per_ton = fields.Monetary(
        string="Repair Cost per Ton Produced", compute="_compute_fms_costs"
    )

    def _compute_fms_costs(self):
        Request = self.env["maintenance.request"]
        LogLine = self.env["fms.production.log.line"]
        costs = {
            equipment.id: (count, cost, downtime)
            for equipment, count, cost, downtime in Request._read_group(
                [("equipment_id", "in", self.ids)],
                groupby=["equipment_id"],
                aggregates=["__count", "repair_cost:sum", "downtime_hours:sum"],
            )
        }
        outputs = {
            machine.id: qty
            for machine, qty in LogLine._read_group(
                [("machine_id", "in", self.ids)],
                groupby=["machine_id"],
                aggregates=["quantity:sum"],
            )
        }
        for equipment in self:
            count, cost, downtime = costs.get(equipment.id, (0, 0.0, 0.0))
            output = outputs.get(equipment.id, 0.0)
            equipment.fms_repair_count = count
            equipment.fms_repair_cost = cost
            equipment.fms_downtime_hours = downtime
            equipment.fms_output_kg = output
            equipment.fms_cost_per_ton = cost / (output / 1000.0) if output else 0.0

    def action_fms_view_repairs(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "maintenance.hr_equipment_request_action"
        )
        action["domain"] = [("equipment_id", "=", self.id)]
        action["context"] = {"default_equipment_id": self.id}
        return action
