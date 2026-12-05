import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_CNIC_PATTERN = re.compile(r"^\d{5}-?\d{7}-?\d$")


class ResPartner(models.Model):
    _inherit = "res.partner"

    cnic = fields.Char(
        string="CNIC",
        help="Computerized National Identity Card number, e.g. 35202-1234567-1.",
    )
    business_name = fields.Char(string="Business Name")
    fms_partner_role = fields.Selection(
        selection=[
            ("supplier", "Supplier"),
            ("buyer", "Buyer"),
            ("both", "Both"),
        ],
        string="Dealer Type",
        help="Whether this dealer sells wheat to the mill, buys finished"
        " products from the mill, or both.",
    )
    fms_buyer_type = fields.Selection(
        selection=[
            ("distributor", "Mill Dealer / Distributor"),
            ("retail", "Retail Customer"),
        ],
        string="Buyer Type",
    )

    @api.constrains("cnic")
    def _check_cnic(self):
        for partner in self:
            if partner.cnic and not _CNIC_PATTERN.match(partner.cnic.strip()):
                raise ValidationError(
                    _("CNIC must have 13 digits, for example 35202-1234567-1.")
                )
