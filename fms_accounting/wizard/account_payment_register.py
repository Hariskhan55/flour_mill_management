from odoo import api, fields, models

from ..models.account_payment import PAYMENT_MODES


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    fms_payment_mode = fields.Selection(
        selection=PAYMENT_MODES,
        string="Paid By",
        compute="_compute_fms_payment_mode",
        store=True,
        readonly=False,
    )
    cheque_number = fields.Char(string="Cheque No.")
    cheque_date = fields.Date(string="Cheque Date")
    cheque_bank = fields.Char(string="Cheque Bank")

    @api.depends("journal_id")
    def _compute_fms_payment_mode(self):
        for wizard in self:
            if wizard.journal_id.type == "cash":
                wizard.fms_payment_mode = "cash"
            elif wizard.fms_payment_mode not in ("cheque", "online", "bank_transfer"):
                wizard.fms_payment_mode = "bank_transfer" if wizard.journal_id else False

    def _fms_payment_extra_vals(self):
        return {
            "fms_payment_mode": self.fms_payment_mode,
            "cheque_number": self.cheque_number,
            "cheque_date": self.cheque_date,
            "cheque_bank": self.cheque_bank,
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        vals.update(self._fms_payment_extra_vals())
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super()._create_payment_vals_from_batch(batch_result)
        vals.update(self._fms_payment_extra_vals())
        return vals
