from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class FmsSalaryAdvance(models.Model):
    _name = "fms.salary.advance"
    _description = "Employee Salary Advance / Loan"
    _inherit = ["mail.thread", "mail.activity.mixin", "fms.audit.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
    )
    employee_id = fields.Many2one(
        "hr.employee", string="Employee", required=True, tracking=True, index=True
    )
    date = fields.Date(
        string="Date Given", default=fields.Date.context_today, required=True, tracking=True
    )
    amount = fields.Monetary(string="Advance Amount", required=True, tracking=True)
    reason = fields.Char(string="Reason")
    recovered_amount = fields.Monetary(
        string="Amount Recovered So Far", default=0.0, tracking=True
    )
    balance = fields.Monetary(
        string="Remaining Balance", compute="_compute_balance", store=True
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", default=lambda self: self.env.company
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("approved", "Approved"),
            ("settled", "Fully Recovered"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        tracking=True,
        copy=False,
    )
    payment_method = fields.Selection(
        selection=[("cash", "Cash"), ("bank", "Bank Transfer")],
        string="Paid By",
        default="cash",
    )
    move_id = fields.Many2one("account.move", string="Advance Entry", readonly=True, copy=False)
    notes = fields.Text(string="Notes")

    @api.depends("amount", "recovered_amount")
    def _compute_balance(self):
        for advance in self:
            advance.balance = advance.amount - advance.recovered_amount

    @api.constrains("amount", "recovered_amount")
    def _check_amounts(self):
        for advance in self:
            if advance.amount < 0 or advance.recovered_amount < 0:
                raise ValidationError(_("Amounts cannot be negative."))
            if advance.recovered_amount > advance.amount:
                raise ValidationError(
                    _("Amount Recovered cannot be greater than the Advance Amount.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("fms.salary.advance") or _("New")
                )
        return super().create(vals_list)

    def action_approve(self):
        """Approving means the advance is handed over: it is posted to
        Accounting as money owed by the employee."""
        helper = self.env["fms.payroll.accounting"]
        for advance in self:
            if advance.state != "draft":
                continue
            if advance.amount <= 0:
                raise UserError(_("The advance amount must be greater than zero."))
            company = advance.company_id
            journal = helper._get_payment_journal(company, advance.payment_method)
            partner = advance.employee_id.sudo().work_contact_id
            label = _("Advance %(ref)s - %(employee)s", ref=advance.name, employee=advance.employee_id.name)
            move = helper._post_entry(
                company,
                journal,
                advance.date,
                advance.name,
                [
                    (helper._get_account("employee_advance", company), partner, label, advance.amount, 0.0),
                    (journal.default_account_id, partner, label, 0.0, advance.amount),
                ],
            )
            advance.write({"state": "approved", "move_id": move.id})

    def action_cancel(self):
        for advance in self:
            if advance.recovered_amount:
                raise UserError(_("%s is already partly recovered and cannot be cancelled.", advance.name))
            if advance.move_id and advance.move_id.state == "posted":
                advance.move_id.sudo()._reverse_moves(
                    [{"ref": _("Reversal of %s", advance.name)}], cancel=True
                )
        self.write({"state": "cancelled", "move_id": False})

    def action_reset_draft(self):
        self.write({"state": "draft"})

    def _register_recovery(self, amount):
        """Called by a payslip when it deducts part of this advance."""
        self.ensure_one()
        new_recovered = max(min(self.recovered_amount + amount, self.amount), 0.0)
        vals = {"recovered_amount": new_recovered}
        if new_recovered >= self.amount:
            vals["state"] = "settled"
        elif self.state == "settled":
            vals["state"] = "approved"
        self.write(vals)
