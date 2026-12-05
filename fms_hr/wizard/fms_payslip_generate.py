from odoo import _, fields, models
from odoo.exceptions import UserError


class FmsPayslipGenerate(models.TransientModel):
    _name = "fms.payslip.generate"
    _description = "Generate Monthly Payslips"

    period_date = fields.Date(
        string="Salary Month",
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        help="Leave empty to make payslips for every active employee.",
    )
    deduct_absence = fields.Boolean(string="Deduct Absent Days")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )

    def action_generate(self):
        self.ensure_one()
        month = self.period_date.replace(day=1)
        employees = self.employee_ids or self.env["hr.employee"].search(
            [("company_id", "=", self.company_id.id)]
        )
        existing = self.env["fms.payslip"].search(
            [("period_date", "=", month), ("employee_id", "in", employees.ids),
             ("company_id", "=", self.company_id.id)]
        ).employee_id
        to_create = employees - existing
        if not to_create:
            raise UserError(_("Every selected employee already has a payslip for this month."))
        slips = self.env["fms.payslip"].create(
            [
                {
                    "employee_id": employee.id,
                    "period_date": month,
                    "deduct_absence": self.deduct_absence,
                    "company_id": self.company_id.id,
                }
                for employee in to_create
            ]
        )
        action = self.env["ir.actions.act_window"]._for_xml_id("fms_hr.action_fms_payslip")
        action["domain"] = [("id", "in", slips.ids)]
        return action
