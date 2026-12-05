from collections import defaultdict

from odoo import api, fields, models

_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"


class FmsStockReportWizard(models.TransientModel):
    _name = "fms.stock.report.wizard"
    _description = "Stock Report (Raw Wheat and Finished Goods)"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    include_value = fields.Boolean(string="Show Stock Value")

    def get_stock_data(self):
        self.ensure_one()
        wheat_tmpl = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        quants = self.env["stock.quant"].search(
            [("company_id", "=", self.company_id.id), ("location_id.usage", "=", "internal")]
        )
        wheat_rows = []
        other = defaultdict(lambda: {"qty": 0.0, "value": 0.0})
        for quant in quants:
            if wheat_tmpl and quant.product_id.product_tmpl_id == wheat_tmpl:
                wheat_rows.append(
                    {
                        "lot": quant.lot_id.name or "",
                        "grade": dict(quant._fields["fms_quality_grade"]._description_selection(self.env)).get(quant.fms_quality_grade, ""),
                        "moisture": quant.lot_id.moisture_percentage,
                        "location": quant.location_id.display_name,
                        "qty": quant.quantity,
                        "value": quant.sudo().value,
                    }
                )
            else:
                key = (quant.product_id.categ_id.display_name, quant.product_id.display_name, quant.product_uom_id.name)
                other[key]["qty"] += quant.quantity
                other[key]["value"] += quant.sudo().value
        groups = defaultdict(list)
        for (category, product, uom), vals in sorted(other.items()):
            if vals["qty"]:
                groups[category].append({"product": product, "uom": uom, **vals})
        return {
            "wheat": wheat_rows,
            "wheat_total": sum(r["qty"] for r in wheat_rows),
            "wheat_value": sum(r["value"] for r in wheat_rows),
            "groups": dict(groups),
        }

    def action_print(self):
        return self.env.ref("fms_dashboard.action_report_fms_stock").report_action(self, config=False)


class FmsDailyProductionWizard(models.TransientModel):
    _name = "fms.daily.production.wizard"
    _description = "Daily Production Report"

    date = fields.Date(required=True, default=fields.Date.context_today)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )

    def get_production_data(self):
        self.ensure_one()
        logs = self.env["fms.production.log"].search(
            [("company_id", "=", self.company_id.id), ("log_date", "=", self.date)],
            order="log_datetime",
        )
        by_product = defaultdict(float)
        by_shift = defaultdict(lambda: {"wheat": 0.0, "output": 0.0})
        shifts = dict(logs._fields["shift"]._description_selection(self.env))
        for log in logs:
            shift = shifts.get(log.shift, "No Shift")
            by_shift[shift]["wheat"] += log.wheat_input_qty
            by_shift[shift]["output"] += log.total_output_qty
            for line in log.output_line_ids:
                by_product[line.product_id.display_name] += line.quantity
        wheat = sum(logs.mapped("wheat_input_qty"))
        output = sum(logs.mapped("total_output_qty"))
        return {
            "logs": logs,
            "by_product": sorted(by_product.items(), key=lambda item: -item[1]),
            "by_shift": [
                {"shift": name, **vals, "yield": vals["output"] / vals["wheat"] * 100 if vals["wheat"] else 0.0}
                for name, vals in by_shift.items()
            ],
            "wheat": wheat,
            "output": output,
            "wastage": max(wheat - output, 0.0),
            "yield": output / wheat * 100 if wheat else 0.0,
        }

    def action_print(self):
        return self.env.ref("fms_dashboard.action_report_fms_daily_production").report_action(self, config=False)
