from odoo import _, api, models
from odoo.exceptions import UserError

# Accounts the mill's payroll posts to. Created on first use when the chart
# of accounts does not have them yet; the accountant can rename or remap them.
_PAYROLL_ACCOUNTS = {
    "salary_expense": ("FMS6101", "Salaries & Wages", "expense"),
    "salary_payable": ("FMS2101", "Salaries Payable", "liability_current"),
    "deductions_payable": ("FMS2102", "Payroll Deductions Payable (Tax / EOBI)", "liability_current"),
    "employee_advance": ("FMS1301", "Employee Advances & Loans", "asset_current"),
}
_PAYROLL_JOURNAL_CODE = "PAY"
# The same accounts in the Pakistan chart of accounts (l10n_pk). Salaries
# Payable is left out on purpose: in that chart it is a supplier-payable
# account, which would show employees in the dealer outstanding report.
_PK_CHART_ACCOUNTS = {
    "salary_expense": "l10n_pk_4211001",  # Salary and Wages
    "employee_advance": "l10n_pk_1122003",  # Loan to Employees
}


class FmsPayrollAccounting(models.AbstractModel):
    """Payroll postings to Accounting, shared by payslips and salary advances."""

    _name = "fms.payroll.accounting"
    _description = "Flour Mill Payroll Accounting Helper"

    @api.model
    def _get_account(self, key, company):
        code, name, account_type = _PAYROLL_ACCOUNTS[key]
        Account = self.env["account.account"].sudo()
        if company.chart_template == "pk" and key in _PK_CHART_ACCOUNTS:
            pk_account = self.env.ref(
                f"account.{company.id}_{_PK_CHART_ACCOUNTS[key]}", raise_if_not_found=False
            )
            if pk_account:
                return pk_account.sudo()
        account = Account.search(
            [("code", "=", code), ("company_ids", "in", company.id)], limit=1
        )
        if not account:
            account = Account.create(
                {
                    "code": code,
                    "name": name,
                    "account_type": account_type,
                    "company_ids": [(6, 0, [company.id])],
                }
            )
        return account

    @api.model
    def _get_payroll_journal(self, company):
        Journal = self.env["account.journal"].sudo()
        journal = Journal.search(
            [("code", "=", _PAYROLL_JOURNAL_CODE), ("company_id", "=", company.id)], limit=1
        )
        if not journal:
            if not company.chart_template:
                raise UserError(
                    _("Set up Accounting (chart of accounts) for %s before posting payroll.", company.name)
                )
            journal = Journal.create(
                {
                    "name": _("Payroll"),
                    "code": _PAYROLL_JOURNAL_CODE,
                    "type": "general",
                    "company_id": company.id,
                }
            )
        return journal

    @api.model
    def _get_payment_journal(self, company, method):
        journal_type = "cash" if method == "cash" else "bank"
        Journal = self.env["account.journal"].sudo()
        journal = Journal.search(
            [("company_id", "=", company.id), ("type", "=", journal_type)], limit=1
        ) or Journal.search(
            [("company_id", "=", company.id), ("type", "in", ("cash", "bank"))], limit=1
        )
        if not journal or not journal.default_account_id:
            raise UserError(
                _("Create a %(type)s journal for %(company)s first.", type=journal_type.title(), company=company.name)
            )
        return journal

    @api.model
    def _post_entry(self, company, journal, date, ref, lines):
        """lines: list of (account, partner, label, debit, credit)."""
        move = self.env["account.move"].sudo().create(
            {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": date,
                "ref": ref,
                "company_id": company.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "account_id": account.id,
                            "partner_id": partner.id if partner else False,
                            "name": label,
                            "debit": debit,
                            "credit": credit,
                        },
                    )
                    for account, partner, label, debit, credit in lines
                    if debit or credit
                ],
            }
        )
        move.action_post()
        return move
