from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    cnic = fields.Char(string="CNIC", help="Computerized National Identity Card number.")
    salary_advance_ids = fields.One2many(
        "fms.salary.advance", "employee_id", string="Salary Advances"
    )
    advance_balance = fields.Monetary(
        string="Outstanding Advance Balance",
        compute="_compute_advance_balance",
        currency_field="currency_id",
    )
    payslip_ids = fields.One2many("fms.payslip", "employee_id", string="Payslips")
    payslip_count = fields.Integer(compute="_compute_payslip_count")

    @api.depends("salary_advance_ids.balance", "salary_advance_ids.state")
    def _compute_advance_balance(self):
        for employee in self:
            open_advances = employee.salary_advance_ids.filtered(
                lambda a: a.state == "approved"
            )
            employee.advance_balance = sum(open_advances.mapped("balance"))

    @api.depends("payslip_ids")
    def _compute_payslip_count(self):
        for employee in self:
            employee.payslip_count = len(employee.payslip_ids)

    def action_view_payslips(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "fms_hr.action_fms_payslip"
        )
        action["domain"] = [("employee_id", "=", self.id)]
        action["context"] = {"default_employee_id": self.id}
        return action
