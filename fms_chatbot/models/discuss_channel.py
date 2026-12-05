from odoo import models


class DiscussChannel(models.Model):
    _inherit = "discuss.channel"

    def _message_post_after_hook(self, message, msg_vals):
        """Let the Flour Mill Chat Room answer messages sent to it (same hook as
        OdooBot in mail_bot). All filtering - private chat with the bot,
        human author, comment messages only - is done by fms.chatbot."""
        result = super()._message_post_after_hook(message, msg_vals)
        self.env["fms.chatbot"]._handle_channel_message(self, message, msg_vals)
        return result
