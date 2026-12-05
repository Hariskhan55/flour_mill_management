from datetime import datetime, time, timedelta

from odoo import api, fields, models

_WHEAT_PRODUCT_XMLID = "fms_wheat_stock.product_wheat_raw_material"
_FLOUR_CATEGORY_XMLIDS = (
    "fms_production.product_category_finished_goods",
    "fms_production.product_category_bran",
    "fms_cleaning.product_category_byproducts",
)


class FmsDashboard(models.AbstractModel):
    """Figures for the owner's dashboard, read live from the other apps.
    Each block is only filled when the user may see that data."""

    _name = "fms.dashboard"
    _description = "Flour Mill Dashboard"

    @api.model
    def get_dashboard_data(self):
        company = self.env.company
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        user = self.env.user
        data = {
            "company": company.name,
            "currency": {
                "symbol": company.currency_id.symbol,
                "position": company.currency_id.position,
            },
            "today": fields.Date.to_string(today),
            "alerts": [],
        }
        if user.has_group("stock.group_stock_user"):
            data.update(self._stock_block(company))
        if user.has_group("fms_base.group_fms_kanta_operator"):
            data.update(self._kanta_block(company, today))
        if user.has_group("mrp.group_mrp_user"):
            data.update(self._production_block(company, today, month_start))
        if user.has_group("sales_team.group_sale_salesman"):
            data.update(self._sales_block(company, today, month_start))
        if user.has_group("fms_base.group_fms_accountant"):
            data.update(self._finance_block(company, month_start))
            data.update(self._purchase_block(company, month_start))
        if user.has_group("fms_base.group_fms_production_supervisor"):
            data.update(self._maintenance_block(company, month_start))
        data["alerts"] = self._alerts(data, company)
        return data

    # ------------------------------------------------------------------
    def _local_day_bounds(self, day):
        """UTC datetimes of the user's local day."""
        tz_now = fields.Datetime.context_timestamp(self, datetime.combine(day, time.min))
        offset = tz_now.utcoffset() or timedelta(0)
        start = datetime.combine(day, time.min) - offset
        return start, start + timedelta(days=1)

    def _stock_block(self, company):
        wheat_tmpl = self.env.ref(_WHEAT_PRODUCT_XMLID, raise_if_not_found=False)
        Quant = self.env["stock.quant"]
        wheat_kg = 0.0
        wheat_by_grade = []
        if wheat_tmpl:
            groups = Quant._read_group(
                [
                    ("company_id", "=", company.id),
                    ("location_id.usage", "=", "internal"),
                    ("product_id.product_tmpl_id", "=", wheat_tmpl.id),
                ],
                groupby=["fms_quality_grade"],
                aggregates=["quantity:sum"],
            )
            grades = dict(Quant._fields["fms_quality_grade"]._description_selection(self.env))
            for grade, qty in groups:
                wheat_kg += qty
                wheat_by_grade.append(
                    {"label": grades.get(grade, "Not graded") if grade else "Not graded", "qty": qty}
                )
        categories = self.env["product.category"]
        for xmlid in _FLOUR_CATEGORY_XMLIDS:
            categories |= self.env.ref(xmlid, raise_if_not_found=False) or self.env["product.category"]
        finished = Quant._read_group(
            [
                ("company_id", "=", company.id),
                ("location_id.usage", "=", "internal"),
                ("product_id.categ_id", "in", categories.ids),
            ],
            groupby=["product_id"],
            aggregates=["quantity:sum"],
            order="quantity:sum desc",
        )
        return {
            "wheat_stock_kg": wheat_kg,
            "wheat_min_kg": company.fms_wheat_min_qty,
            "wheat_by_grade": wheat_by_grade,
            "finished_stock": [
                {"product": product.display_name, "qty": qty} for product, qty in finished if qty
            ],
        }

    def _kanta_block(self, company, today):
        start, end = self._local_day_bounds(today)
        entries = self.env["fms.weighbridge.entry"].search(
            [
                ("company_id", "=", company.id),
                ("state", "=", "confirmed"),
                ("entry_date", ">=", start),
                ("entry_date", "<", end),
            ]
        )
        return {
            "kanta_trucks_today": len(entries),
            "kanta_wheat_today_kg": sum(entries.mapped("net_weight_kg")),
        }

    def _production_block(self, company, today, month_start):
        Log = self.env["fms.production.log"]

        def totals(domain):
            result = Log._read_group(
                domain + [("company_id", "=", company.id)],
                aggregates=["wheat_input_qty:sum", "total_output_qty:sum", "wastage_qty:sum"],
            )[0]
            wheat, output, wastage = (value or 0.0 for value in result)
            return {
                "wheat": wheat,
                "output": output,
                "wastage": wastage,
                "yield": output / wheat * 100.0 if wheat else 0.0,
            }

        by_product = self.env["fms.production.log.line"]._read_group(
            [("company_id", "=", company.id), ("log_date", "=", today)],
            groupby=["product_id"],
            aggregates=["quantity:sum"],
            order="quantity:sum desc",
        )
        last_days = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            day_totals = totals([("log_date", "=", day)])
            last_days.append({"date": fields.Date.to_string(day), **day_totals})
        return {
            "production_today": totals([("log_date", "=", today)]),
            "production_month": totals([("log_date", ">=", month_start), ("log_date", "<=", today)]),
            "production_today_by_product": [
                {"product": product.display_name, "qty": qty} for product, qty in by_product
            ],
            "production_last_days": last_days,
            "open_milling_batches": self.env["mrp.production"].search_count(
                [("company_id", "=", company.id), ("state", "in", ("confirmed", "progress", "to_close"))]
            ),
        }

    def _sales_block(self, company, today, month_start):
        SaleOrder = self.env["sale.order"]
        start, end = self._local_day_bounds(today)
        month_begin, _ = self._local_day_bounds(month_start)

        def amount(domain):
            return SaleOrder._read_group(
                domain + [("company_id", "=", company.id), ("state", "=", "sale")],
                aggregates=["amount_total:sum"],
            )[0][0] or 0.0

        return {
            "sales_today": amount([("date_order", ">=", start), ("date_order", "<", end)]),
            "sales_month": amount([("date_order", ">=", month_begin), ("date_order", "<", end)]),
            "sales_to_deliver": SaleOrder.search_count(
                [("company_id", "=", company.id), ("state", "=", "sale"), ("delivery_status", "in", ("pending", "partial"))]
            ),
        }

    def _finance_block(self, company, month_start):
        AML = self.env["account.move.line"]
        base = [("company_id", "=", company.id), ("parent_state", "=", "posted")]

        def balance(domain):
            return AML._read_group(base + domain, aggregates=["balance:sum"])[0][0] or 0.0

        cash = balance([("account_id.account_type", "=", "asset_cash"), ("journal_id.type", "=", "cash")])
        liquidity_total = balance([("account_type", "=", "asset_cash")])
        outstanding = self.env["fms.dealer.outstanding"]._read_group(
            [("company_id", "=", company.id)],
            aggregates=["receivable_amount:sum", "payable_amount:sum", "overdue_amount:sum"],
        )[0]
        receivable, payable, overdue = (value or 0.0 for value in outstanding)
        top_overdue = self.env["fms.dealer.outstanding"].search(
            [("company_id", "=", company.id), ("overdue_amount", ">", 0)],
            order="overdue_amount desc",
            limit=5,
        )
        expenses_month = self.env["hr.expense"]._read_group(
            [("company_id", "=", company.id), ("date", ">=", month_start), ("state", "not in", ("draft", "refused"))],
            aggregates=["total_amount:sum"],
        )[0][0] or 0.0
        payroll_month = self.env["fms.payslip"]._read_group(
            [("company_id", "=", company.id), ("period_date", "=", month_start), ("state", "in", ("confirmed", "paid"))],
            aggregates=["net_salary:sum"],
        )[0][0] or 0.0
        return {
            "cash_balance": cash,
            "bank_balance": liquidity_total - cash,
            "receivable": receivable,
            "payable": payable,
            "overdue": overdue,
            "top_overdue": [
                {"partner": rec.partner_id.display_name, "amount": rec.overdue_amount, "since": fields.Date.to_string(rec.oldest_due_date)}
                for rec in top_overdue
            ],
            "expenses_month": expenses_month,
            "payroll_month": payroll_month,
        }

    def _purchase_block(self, company, month_start):
        groups = self.env["purchase.report"]._read_group(
            [
                ("company_id", "=", company.id),
                ("state", "=", "purchase"),
                ("date_approve", ">=", fields.Datetime.to_datetime(month_start)),
            ],
            groupby=["market_type"],
            aggregates=["qty_ordered:sum", "untaxed_total:sum"],
        )
        labels = {"government": "Government Quota", "open": "Open Market"}
        return {
            "purchase_comparison": [
                {
                    "market": labels.get(market, market or "Open Market"),
                    "qty": qty or 0.0,
                    "amount": amount or 0.0,
                    "avg_rate": (amount / qty) if qty else 0.0,
                }
                for market, qty, amount in groups
            ]
        }

    def _maintenance_block(self, company, month_start):
        Request = self.env["maintenance.request"]
        month = Request._read_group(
            [("company_id", "=", company.id), ("request_date", ">=", month_start)],
            aggregates=["repair_cost:sum", "downtime_hours:sum"],
        )[0]
        return {
            "open_repairs": Request.search_count(
                [("company_id", "=", company.id), ("stage_id.done", "=", False), ("archive", "=", False)]
            ),
            "repair_cost_month": month[0] or 0.0,
            "downtime_month": month[1] or 0.0,
        }

    def _alerts(self, data, company):
        alerts = []
        if "wheat_stock_kg" in data and company.fms_wheat_min_qty and data["wheat_stock_kg"] < company.fms_wheat_min_qty:
            alerts.append({"level": "critical", "text": "Wheat stock is below the minimum. Buy wheat so production does not stop."})
        if data.get("overdue"):
            alerts.append({"level": "warning", "text": "Some dealers have overdue payments. See Dealer Outstanding."})
        month_yield = data.get("production_month", {}).get("yield")
        today_yield = data.get("production_today", {}).get("yield")
        if month_yield and today_yield and today_yield < month_yield - 3:
            alerts.append({"level": "warning", "text": "Today's yield is more than 3 points below this month's average."})
        if data.get("open_repairs"):
            alerts.append({"level": "info", "text": "%s machine repair(s) are still open." % data["open_repairs"]})
        return alerts
