from odoo import api, fields, models

PAYMENT_MODES = [
    ("cash", "Cash"),
    ("bank_transfer", "Bank Transfer"),
    ("cheque", "Cheque"),
    ("online", "Online"),
]


class AccountPayment(models.Model):
    _name = "account.payment"
    _inherit = ["account.payment", "fms.audit.mixin"]

    fms_payment_mode = fields.Selection(
        selection=PAYMENT_MODES,
        string="Paid By",
        compute="_compute_fms_payment_mode",
        store=True,
        readonly=False,
        tracking=True,
        help="Cash, Bank Transfer, Cheque or Online. Filled from the journal"
        " (Cash journal -> Cash, Bank journal -> Bank Transfer); change it for"
        " cheques and online payments.",
    )
    cheque_number = fields.Char(string="Cheque No.", tracking=True)
    cheque_date = fields.Date(string="Cheque Date")
    cheque_bank = fields.Char(string="Cheque Bank")

    @api.depends("payment_method_line_id", "journal_id")
    def _compute_outstanding_account_id(self):
        """Odoo Community has no bank reconciliation, so a payment left on an
        "outstanding" account would never reach the cash/bank account. Post
        cash and bank payments straight to the journal's own account instead,
        which keeps the Cash Book, Bank Book and dealer ledgers correct."""
        super()._compute_outstanding_account_id()
        for payment in self:
            if (
                not payment.outstanding_account_id
                and payment.journal_id.type in ("cash", "bank")
                and payment.journal_id.default_account_id
            ):
                payment.outstanding_account_id = payment.journal_id.default_account_id

    @api.depends("journal_id")
    def _compute_fms_payment_mode(self):
        for payment in self:
            if payment.journal_id.type == "cash":
                payment.fms_payment_mode = "cash"
            elif payment.fms_payment_mode not in ("cheque", "online", "bank_transfer"):
                payment.fms_payment_mode = "bank_transfer" if payment.journal_id else False
