from odoo import _, api, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    @api.model
    def _fms_ensure_cash_journal(self, companies):
        """A flour mill runs mostly on cash: make sure every company with a
        chart of accounts has a Cash journal, so cash payments, the Cash Book
        and "Cash in Hand" on the dashboard do not fall back to the bank."""
        Journal = self.sudo()
        for company in companies.filtered("chart_template"):
            if Journal.search_count([("company_id", "=", company.id), ("type", "=", "cash")], limit=1):
                continue
            code = "CSH1"
            while Journal.search_count([("company_id", "=", company.id), ("code", "=", code)], limit=1):
                code = f"CSH{int(code[3:]) + 1}"
            Journal.create({"name": _("Cash"), "type": "cash", "code": code, "company_id": company.id})


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _post_load_data(self, template_code, company, template_data):
        result = super()._post_load_data(template_code, company, template_data)
        self.env["account.journal"]._fms_ensure_cash_journal(company or self.env.company)
        return result
