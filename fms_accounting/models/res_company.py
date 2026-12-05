import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

PAKISTAN_TZ = "Asia/Karachi"


class ResCompany(models.Model):
    _inherit = "res.company"

    @api.model
    def _fms_setup_pakistan(self, companies):
        """Set the flour mill up for Pakistan: country Pakistan, the Pakistan
        chart of accounts and taxes (l10n_pk), which also makes PKR the
        company currency, and Pakistan time for users without a timezone.

        The chart is only switched while the company has no accounting
        entries yet; Odoo cannot change the chart or currency after that."""
        pakistan = self.env.ref("base.pk")
        self.env.ref("base.PKR").sudo().active = True
        ChartTemplate = self.env["account.chart.template"]
        for company in companies.sudo():
            if (
                company.country_id
                and company.country_id != pakistan
                and company.chart_template not in (False, "generic_coa")
            ):
                continue  # a company deliberately set up for another country
            # (the generic chart sets the country to the US on its own, so
            # a company on it was never really set up for another country)
            if company.chart_template != "pk":
                if company.root_id._existing_accounting():
                    _logger.warning(
                        "%s already has accounting entries: its chart of accounts and"
                        " currency are left as they are.", company.name,
                    )
                    continue
                company.country_id = pakistan
                ChartTemplate.try_loading("pk", company, install_demo=False)
            if not company.partner_id.tz:
                company.partner_id.tz = PAKISTAN_TZ
        users = self.env["res.users"].sudo().search(
            [("company_ids", "in", companies.ids), ("tz", "=", False)]
        )
        users.tz = PAKISTAN_TZ

    @api.model
    def _fms_schedule_pakistan_setup(self):
        """Run the Pakistan setup once the registry is fully loaded, in place
        of Odoo's own chart auto-install (which would load the generic chart
        when the company has no country yet)."""
        registry = self.env.registry
        odoo_chart_install = getattr(registry, "_auto_install_template", None)

        def setup(env):
            env["res.company"]._fms_setup_pakistan(env["res.company"].search([]))
            if odoo_chart_install and not env.company.chart_template:
                odoo_chart_install(env)
            env["account.journal"]._fms_ensure_cash_journal(env["res.company"].search([]))

        if registry.loaded:
            setup(self.env)
        else:
            registry._auto_install_template = setup
