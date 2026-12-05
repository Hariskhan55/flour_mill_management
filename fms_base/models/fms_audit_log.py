from odoo import api, fields, models

# Field types whose value changes are not written to the activity log
# (relations to many records, files and rich text would make it unreadable).
_SKIPPED_FIELD_TYPES = {"one2many", "many2many", "binary", "html", "properties"}
_SKIPPED_FIELD_NAMES = {
    "write_date",
    "write_uid",
    "create_date",
    "create_uid",
    "message_main_attachment_id",
}


class FmsAuditLog(models.Model):
    _name = "fms.audit.log"
    _description = "Flour Mill Activity Log"
    _order = "id desc"
    _rec_name = "record_name"

    date = fields.Datetime(
        string="Date & Time", default=fields.Datetime.now, readonly=True, index=True
    )
    user_id = fields.Many2one("res.users", string="User", readonly=True, index=True)
    model = fields.Char(string="Model", readonly=True, index=True)
    model_description = fields.Char(string="Document Type", readonly=True)
    res_id = fields.Integer(string="Record ID", readonly=True)
    record_name = fields.Char(string="Document", readonly=True)
    action = fields.Selection(
        selection=[
            ("create", "Created"),
            ("write", "Changed"),
            ("unlink", "Deleted"),
        ],
        string="Action",
        readonly=True,
        index=True,
    )
    changes = fields.Text(string="Changes", readonly=True)
    company_id = fields.Many2one(
        "res.company", string="Company", readonly=True, default=lambda self: self.env.company
    )

    def action_open_record(self):
        self.ensure_one()
        if self.action == "unlink" or self.model not in self.env:
            return False
        record = self.env[self.model].browse(self.res_id).exists()
        if not record:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": self.model,
            "res_id": self.res_id,
            "view_mode": "form",
            "target": "current",
        }


class FmsAuditMixin(models.AbstractModel):
    """Writes one activity log row for every create, change and delete.

    Inherit it next to the model's own _inherit, for example
    ``_inherit = ["purchase.order", "fms.audit.mixin"]``.
    """

    _name = "fms.audit.mixin"
    _description = "Flour Mill Activity Log Mixin"

    def _fms_audit_fields(self, field_names):
        result = []
        for name in field_names:
            field = self._fields.get(name)
            if (
                not field
                or not field.store
                or field.compute
                or field.type in _SKIPPED_FIELD_TYPES
                or name in _SKIPPED_FIELD_NAMES
                or name.startswith("message_")
                or name.startswith("activity_")
            ):
                continue
            result.append(name)
        return result

    def _fms_audit_value(self, field_name):
        field = self._fields[field_name]
        value = self[field_name]
        if field.type == "many2one":
            return value.display_name or ""
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(value, value or "")
        if field.type == "boolean":
            return "Yes" if value else "No"
        if value is False or value is None:
            return ""
        return str(value)

    def _fms_audit_write_log(self, action, changes_by_record=None):
        if self.env.context.get("fms_no_audit") or not self:
            return
        description = self.env["ir.model"]._get(self._name).name or self._name
        vals_list = []
        for record in self:
            vals_list.append(
                {
                    "user_id": self.env.uid,
                    "model": self._name,
                    "model_description": description,
                    "res_id": record.id,
                    "record_name": record.display_name,
                    "action": action,
                    "changes": (changes_by_record or {}).get(record.id, ""),
                    "company_id": self.env.company.id,
                }
            )
        self.env["fms.audit.log"].sudo().create(vals_list)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._fms_audit_write_log("create")
        return records

    def write(self, vals):
        if self.env.context.get("fms_no_audit"):
            return super().write(vals)
        audited = self._fms_audit_fields(vals.keys())
        if not audited:
            return super().write(vals)
        old_values = {
            record.id: {name: record._fms_audit_value(name) for name in audited}
            for record in self
        }
        result = super().write(vals)
        changes_by_record = {}
        for record in self:
            lines = []
            for name in audited:
                old = old_values[record.id][name]
                new = record._fms_audit_value(name)
                if old != new:
                    label = record._fields[name].get_description(self.env)["string"]
                    lines.append(f"{label}: {old or '-'} -> {new or '-'}")
            if lines:
                changes_by_record[record.id] = "\n".join(lines)
        changed = self.filtered(lambda r: r.id in changes_by_record)
        changed._fms_audit_write_log("write", changes_by_record)
        return result

    def unlink(self):
        self._fms_audit_write_log("unlink")
        return super().unlink()
