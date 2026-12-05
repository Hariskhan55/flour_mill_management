from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["account.journal"]._fms_ensure_cash_journal(env["res.company"].search([]))
