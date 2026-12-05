from odoo import _, api, fields, models
from odoo.exceptions import UserError

_WHEAT_PRODUCT_TMPL_XMLID = "fms_wheat_stock.product_wheat_raw_material"

_VALUATION_ACCOUNT_CODE = "FMS1401"
_VALUATION_ACCOUNT_NAME = "Wheat Stock Valuation"
_WASTAGE_ACCOUNT_CODE = "FMS5401"
_WASTAGE_ACCOUNT_NAME = "Wheat Wastage & Production Loss"


class FmsAccountingSetupWizard(models.TransientModel):
    """A deliberate, one-click setup step for the mill's accountant.

    This wizard never changes accounting configuration on its own -- it only
    acts when the accountant opens it and clicks the button, since chart of
    accounts and inventory valuation decisions should be a conscious choice,
    not something a module silently changes on install.
    """

    _name = "fms.accounting.setup.wizard"
    _description = "Flour Mill Accounting Setup Wizard"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
        required=True,
    )
    wheat_categ_id = fields.Many2one(
        "product.category",
        string="Wheat Product Category",
        compute="_compute_wheat_categ_id",
    )
    current_valuation = fields.Selection(
        selection=[
            ("periodic", "Periodic (at closing)"),
            ("real_time", "Perpetual (at invoicing)"),
        ],
        string="Current Wheat Valuation Method",
        compute="_compute_current_settings",
    )
    valuation_account_id = fields.Many2one(
        "account.account",
        string="Wheat Stock Valuation Account",
        compute="_compute_current_settings",
    )
    wastage_account_id = fields.Many2one(
        "account.account",
        string="Wheat Wastage & Production Loss Account",
        compute="_compute_current_settings",
    )
    is_configured = fields.Boolean(
        string="Already Configured", compute="_compute_current_settings"
    )

    @api.depends("company_id")
    def _compute_wheat_categ_id(self):
        product_tmpl = self.env.ref(_WHEAT_PRODUCT_TMPL_XMLID, raise_if_not_found=False)
        for wizard in self:
            wizard.wheat_categ_id = product_tmpl.categ_id if product_tmpl else False

    @api.depends("wheat_categ_id", "company_id")
    def _compute_current_settings(self):
        for wizard in self:
            categ = wizard.wheat_categ_id
            if not categ:
                wizard.current_valuation = False
                wizard.valuation_account_id = False
                wizard.wastage_account_id = False
                wizard.is_configured = False
                continue
            categ_for_company = categ.with_company(wizard.company_id)
            valuation_account = categ_for_company.property_stock_valuation_account_id
            loss_location = wizard._get_inventory_loss_location()
            wastage_account = loss_location.valuation_account_id if loss_location else False

            wizard.current_valuation = categ_for_company.property_valuation
            wizard.valuation_account_id = valuation_account
            wizard.wastage_account_id = wastage_account
            wizard.is_configured = bool(
                categ_for_company.property_valuation == "real_time"
                and valuation_account
                and wastage_account
            )

    def _get_or_create_account(self, code, name, account_type):
        self.ensure_one()
        account = self.env["account.account"].search(
            [("code", "=", code), ("company_ids", "in", self.company_id.id)],
            limit=1,
        )
        if not account:
            account = self.env["account.account"].create(
                {
                    "code": code,
                    "name": name,
                    "account_type": account_type,
                    "company_ids": [(6, 0, [self.company_id.id])],
                }
            )
        return account

    def _get_inventory_loss_location(self):
        """The same company inventory-loss location that fms_cleaning posts
        wastage moves to (the one Odoo's own Scrap feature also uses)."""
        self.ensure_one()
        location = self.env["stock.location"].search(
            [("usage", "=", "inventory"), ("company_id", "=", self.company_id.id)],
            limit=1,
        )
        if not location:
            location = self.env["stock.location"].search(
                [("usage", "=", "inventory"), ("company_id", "=", False)], limit=1
            )
        return location

    def action_configure_wastage_accounting(self):
        self.ensure_one()
        if not self.wheat_categ_id:
            raise UserError(
                _(
                    "The Wheat (Raw Material) product could not be found. "
                    "Make sure the fms_wheat_stock module is installed."
                )
            )

        valuation_account = self._get_or_create_account(
            _VALUATION_ACCOUNT_CODE, _VALUATION_ACCOUNT_NAME, "asset_current"
        )
        wastage_account = self._get_or_create_account(
            _WASTAGE_ACCOUNT_CODE, _WASTAGE_ACCOUNT_NAME, "expense"
        )
        if not valuation_account.account_stock_variation_id:
            valuation_account.account_stock_variation_id = wastage_account.id

        categ = self.wheat_categ_id.with_company(self.company_id)
        categ.write(
            {
                "property_valuation": "real_time",
                "property_cost_method": categ.property_cost_method or "average",
                "property_stock_valuation_account_id": valuation_account.id,
            }
        )

        # This is the piece that actually makes wastage post to Accounting:
        # Odoo only creates an automated journal entry for a stock move when
        # either its source or destination LOCATION has its own
        # valuation_account_id set (this is separate from, and in addition
        # to, the product category's Stock Valuation account above). For an
        # outgoing move to the inventory-loss location, that location's
        # valuation_account_id is used as the expense (debit) side.
        loss_location = self._get_inventory_loss_location()
        if not loss_location:
            raise UserError(
                _("No inventory-loss location found for company %s.")
                % self.company_id.name
            )
        if not loss_location.valuation_account_id:
            loss_location.valuation_account_id = wastage_account.id

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Wastage Accounting Configured"),
                "message": _(
                    "Wheat is now valued using Perpetual (real-time) valuation. "
                    "Any wastage recorded going forward by the Wheat Washing & "
                    "Cleaning module will automatically create an accounting "
                    "entry in '%s'."
                )
                % wastage_account.name,
                "type": "success",
                "sticky": True,
            },
        }
