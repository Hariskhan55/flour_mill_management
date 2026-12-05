from odoo import _, api, fields, models

_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"


class StockQuant(models.Model):
    _inherit = "stock.quant"

    fms_quality_grade = fields.Selection(
        related="lot_id.quality_grade",
        string="Quality Grade",
        store=True,
    )
    fms_categ_id = fields.Many2one(
        related="product_id.categ_id",
        string="Category",
        store=True,
    )

    @api.model
    def _fms_check_low_wheat_stock(self):
        """Daily check: warn the Flour Mill admins when wheat stock is low."""
        wheat_tmpl = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        if not wheat_tmpl:
            return
        activity_type = self.env.ref(
            "fms_wheat_stock.mail_activity_type_low_wheat", raise_if_not_found=False
        )
        admin_group = self.env.ref("fms_base.group_fms_admin")
        for company in self.env["res.company"].search([("fms_wheat_min_qty", ">", 0)]):
            product = wheat_tmpl.with_company(company).product_variant_id
            on_hand = product.with_context(allowed_company_ids=[company.id]).qty_available
            if on_hand >= company.fms_wheat_min_qty:
                continue
            users = admin_group.all_user_ids.filtered(
                lambda u: company in u.company_ids and not u.share
            ) - self.env.ref("base.user_root")
            existing = self.env["mail.activity"].search(
                [
                    ("res_model", "=", "product.template"),
                    ("res_id", "=", wheat_tmpl.id),
                    ("activity_type_id", "=", activity_type.id if activity_type else False),
                ]
            )
            for user in users - existing.user_id:
                wheat_tmpl.activity_schedule(
                    activity_type_id=activity_type.id if activity_type else False,
                    summary=_("Low wheat stock"),
                    note=_(
                        "Wheat in stock is %(qty)s kg, below the minimum of %(min)s kg"
                        " for %(company)s. Buy more wheat so production does not stop.",
                        qty=round(on_hand, 2),
                        min=company.fms_wheat_min_qty,
                        company=company.name,
                    ),
                    user_id=user.id,
                )
