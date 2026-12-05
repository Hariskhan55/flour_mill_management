import calendar
from datetime import datetime, time, timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class FmsPayslip(models.Model):
    _name = "fms.payslip"
    _description = "Monthly Salary Payslip"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "period_date desc, id desc"

    _employee_period_uniq = models.Constraint(
        "unique(employee_id, period_date, company_id)",
        "A payslip for this employee and month already exists.",
    )

    name = fields.Char(
        string="Payslip No.",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    employee_id = fields.Many2one(
        "hr.employee", string="Employee", required=True, tracking=True, index=True
    )
    job_id = fields.Many2one(related="employee_id.job_id", string="Role", store=True)
    department_id = fields.Many2one(
        related="employee_id.department_id", string="Department", store=True
    )
    period_date = fields.Date(
        string="Salary Month",
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
        help="Any date within the salary month this payslip covers.",
        tracking=True,
    )
    period_display = fields.Char(string="Month", compute="_compute_period_display", store=True)

    # Attendance
    working_days = fields.Float(
        string="Working Days",
        compute="_compute_attendance",
        store=True,
        readonly=False,
        help="Working days in the month from the employee's working schedule.",
    )
    present_days = fields.Float(
        string="Days Present",
        compute="_compute_attendance",
        store=True,
        readonly=False,
        help="Days with at least one attendance check-in.",
    )
    paid_leave_days = fields.Float(string="Paid Leave Days", default=0.0)
    absent_days = fields.Float(string="Days Absent", compute="_compute_absent_days", store=True)
    deduct_absence = fields.Boolean(
        string="Deduct Absent Days",
        help="Cut the salary for days absent (basic salary / working days x days absent).",
    )
    absence_deduction = fields.Monetary(
        string="Absence Deduction", compute="_compute_net_salary", store=True
    )

    basic_salary = fields.Monetary(
        string="Basic Salary",
        required=True,
        tracking=True,
        compute="_compute_basic_salary",
        store=True,
        readonly=False,
        precompute=True,
    )
    allowances = fields.Monetary(string="Allowances", default=0.0, tracking=True)
    overtime_amount = fields.Monetary(string="Overtime", default=0.0, tracking=True)
    gross_salary = fields.Monetary(
        string="Gross Salary", compute="_compute_net_salary", store=True
    )
    other_deductions = fields.Monetary(
        string="Other Deductions",
        default=0.0,
        tracking=True,
        help="Use this field for tax, EOBI, Provident Fund, or any other"
        " deduction, once the exact amounts have been confirmed with your"
        " accountant. This module does not calculate these automatically.",
    )
    advance_id = fields.Many2one(
        "fms.salary.advance",
        string="Advance Being Recovered",
        domain="[('employee_id', '=', employee_id), ('state', '=', 'approved'), ('balance', '>', 0)]",
    )
    advance_deduction_amount = fields.Monetary(string="Advance Deduction", default=0.0)
    net_salary = fields.Monetary(
        string="Net Salary", compute="_compute_net_salary", store=True, tracking=True
    )

    payment_method = fields.Selection(
        selection=[("cash", "Cash"), ("bank", "Bank Transfer")],
        string="Payment Method",
        default="bank",
    )
    payment_date = fields.Date(string="Payment Date")
    move_id = fields.Many2one("account.move", string="Salary Entry", readonly=True, copy=False)
    payment_move_id = fields.Many2one(
        "account.move", string="Payment Entry", readonly=True, copy=False
    )

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    notes = fields.Text(string="Notes")

    @api.depends("period_date")
    def _compute_period_display(self):
        for slip in self:
            if slip.period_date:
                slip.period_display = "{} {}".format(
                    calendar.month_name[slip.period_date.month], slip.period_date.year
                )
            else:
                slip.period_display = False

    @api.depends("employee_id")
    def _compute_basic_salary(self):
        for slip in self:
            if slip.employee_id and not slip.basic_salary:
                slip.basic_salary = slip.employee_id.sudo().wage
            elif not slip.basic_salary:
                slip.basic_salary = 0.0

    def _period_bounds(self):
        self.ensure_one()
        start = self.period_date.replace(day=1)
        last_day = calendar.monthrange(start.year, start.month)[1]
        end = start.replace(day=last_day)
        return start, end

    @api.depends("employee_id", "period_date")
    def _compute_attendance(self):
        for slip in self:
            if not slip.employee_id or not slip.period_date:
                slip.working_days = 0.0
                slip.present_days = 0.0
                continue
            start, end = slip._period_bounds()
            start_dt = datetime.combine(start, time.min)
            end_dt = datetime.combine(end, time.max)
            employee = slip.employee_id.sudo()
            work = employee._get_work_days_data_batch(
                start_dt, end_dt, compute_leaves=False
            ).get(employee.id, {})
            slip.working_days = work.get("days", 0.0)
            attendances = self.env["hr.attendance"].sudo().search(
                [
                    ("employee_id", "=", employee.id),
                    ("check_in", ">=", start_dt),
                    ("check_in", "<=", end_dt + timedelta(seconds=1)),
                ]
            )
            slip.present_days = len(
                {fields.Datetime.context_timestamp(slip, a.check_in).date() for a in attendances}
            )

    @api.depends("working_days", "present_days", "paid_leave_days")
    def _compute_absent_days(self):
        for slip in self:
            slip.absent_days = max(
                slip.working_days - slip.present_days - slip.paid_leave_days, 0.0
            )

    @api.depends(
        "basic_salary",
        "allowances",
        "overtime_amount",
        "other_deductions",
        "advance_deduction_amount",
        "deduct_absence",
        "absent_days",
        "working_days",
    )
    def _compute_net_salary(self):
        for slip in self:
            absence = 0.0
            if slip.deduct_absence and slip.working_days:
                absence = slip.currency_id.round(
                    slip.basic_salary / slip.working_days * slip.absent_days
                )
            gross = slip.basic_salary + slip.allowances + slip.overtime_amount
            slip.absence_deduction = absence
            slip.gross_salary = gross
            slip.net_salary = (
                gross - absence - slip.other_deductions - slip.advance_deduction_amount
            )

    @api.onchange("period_date")
    def _onchange_period_date_normalize(self):
        if self.period_date and self.period_date.day != 1:
            self.period_date = self.period_date.replace(day=1)

    @api.constrains(
        "basic_salary", "allowances", "overtime_amount", "other_deductions", "advance_deduction_amount"
    )
    def _check_amounts(self):
        for slip in self:
            if (
                slip.basic_salary < 0
                or slip.allowances < 0
                or slip.overtime_amount < 0
                or slip.other_deductions < 0
                or slip.advance_deduction_amount < 0
            ):
                raise ValidationError(_("Amounts cannot be negative."))

    @api.constrains("advance_id", "advance_deduction_amount")
    def _check_advance_deduction(self):
        for slip in self:
            if slip.advance_deduction_amount and not slip.advance_id:
                raise ValidationError(
                    _("Select which Advance is being recovered before entering an amount.")
                )
            if (
                slip.state == "draft"
                and slip.advance_id
                and slip.advance_deduction_amount > slip.advance_id.balance
            ):
                raise ValidationError(
                    _(
                        "Advance Deduction (%(deduction)s) cannot be greater than "
                        "the advance's remaining balance (%(balance)s).",
                        deduction=slip.advance_deduction_amount,
                        balance=slip.advance_id.balance,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.payslip") or _("New")
                )
            if vals.get("period_date"):
                day1 = fields.Date.from_string(vals["period_date"]).replace(day=1)
                vals["period_date"] = day1
        return super().create(vals_list)

    # ------------------------------------------------------------------
    # Accounting
    # ------------------------------------------------------------------
    def _post_salary_entry(self):
        """Salary expense against salaries payable (and the advance recovered,
        and deductions to pay on), when the payslip is confirmed."""
        self.ensure_one()
        helper = self.env["fms.payroll.accounting"]
        company = self.company_id
        partner = self.employee_id.sudo().work_contact_id
        label = _("Salary %(month)s - %(employee)s", month=self.period_display, employee=self.employee_id.name)
        lines = [
            (helper._get_account("salary_expense", company), partner, label,
             self.gross_salary - self.absence_deduction, 0.0),
            (helper._get_account("deductions_payable", company), partner,
             _("Deductions - %s", label), 0.0, self.other_deductions),
            (helper._get_account("employee_advance", company), partner,
             _("Advance recovery - %s", label), 0.0, self.advance_deduction_amount),
            (helper._get_account("salary_payable", company), partner, label, 0.0, self.net_salary),
        ]
        return helper._post_entry(
            company, helper._get_payroll_journal(company), self.period_date, self.name, lines
        )

    def _post_payment_entry(self):
        self.ensure_one()
        helper = self.env["fms.payroll.accounting"]
        company = self.company_id
        journal = helper._get_payment_journal(company, self.payment_method)
        partner = self.employee_id.sudo().work_contact_id
        label = _("Salary paid %(month)s - %(employee)s", month=self.period_display, employee=self.employee_id.name)
        lines = [
            (helper._get_account("salary_payable", company), partner, label, self.net_salary, 0.0),
            (journal.default_account_id, partner, label, 0.0, self.net_salary),
        ]
        return helper._post_entry(company, journal, self.payment_date, self.name, lines)

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_confirm(self):
        for slip in self:
            if slip.state != "draft":
                continue
            if slip.net_salary < 0:
                raise UserError(_("Net salary of %s cannot be negative.", slip.name))
            if slip.advance_id and slip.advance_deduction_amount > 0:
                slip.advance_id._register_recovery(slip.advance_deduction_amount)
            vals = {"state": "confirmed"}
            if slip.gross_salary:
                vals["move_id"] = slip._post_salary_entry().id
            slip.write(vals)

    def action_mark_paid(self):
        for slip in self:
            if slip.state != "confirmed":
                raise UserError(_("Only confirmed payslips can be marked as paid."))
            slip.payment_date = slip.payment_date or fields.Date.context_today(self)
            vals = {"state": "paid"}
            if slip.net_salary > 0:
                vals["payment_move_id"] = slip._post_payment_entry().id
            slip.write(vals)

    def action_cancel(self):
        for slip in self:
            if slip.state == "paid":
                raise UserError(_("A paid payslip cannot be cancelled."))
            if slip.state == "confirmed":
                if slip.move_id and slip.move_id.state == "posted":
                    slip.move_id.sudo()._reverse_moves(
                        [{"ref": _("Reversal of %s", slip.name)}], cancel=True
                    )
                if slip.advance_id and slip.advance_deduction_amount > 0:
                    slip.advance_id._register_recovery(-slip.advance_deduction_amount)
        self.write({"state": "cancelled"})

    def action_reset_draft(self):
        self.write({"state": "draft", "move_id": False})
