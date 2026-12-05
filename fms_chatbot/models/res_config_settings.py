from odoo import fields, models

from .fms_chatbot import ADMIN_GROUP_XMLID, PARAM_ENABLED, PARAM_OWNER


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    fms_chatbot_enabled = fields.Boolean(
        string="Flour Mill Chat",
        config_parameter=PARAM_ENABLED,
        help="When switched off, the Flour Mill Chat Room only replies that it is off.",
    )
    fms_chatbot_owner_id = fields.Many2one(
        "res.users",
        string="Mill Owner",
        config_parameter=PARAM_OWNER,
        domain=lambda self: [
            ("share", "=", False),
            ("all_group_ids", "in", self.env.ref(ADMIN_GROUP_XMLID).ids),
        ],
        help="Gets a welcome message from the bot and can ask every topic."
        " Only Flour Mill admins can be chosen, because only they may see all figures.",
    )

    def set_values(self):
        super().set_values()
        if self.fms_chatbot_enabled and self.fms_chatbot_owner_id:
            self.env["fms.chatbot"]._send_welcome(self.fms_chatbot_owner_id)
