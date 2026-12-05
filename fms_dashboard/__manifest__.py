{
    "name": "Flour Mill Management System",
    "version": "19.0.1.1.0",
    "category": "Manufacturing/Flour Mill",
    "summary": "Complete flour mill system: wheat purchase, kanta, godown, washing, milling, packing, sales, payments, accounts, staff, expenses, machines, reports and dashboard.",
    "description": """
Flour Mill Management System
============================
Install this one app to get the whole system (all 15 modules of the requirement document).

This module adds Reports and Dashboard (Module 14):
- Owner dashboard: today's wheat in, production, yield, sales, cash and bank, dealer credit, expenses, stock alerts and machine downtime
- Daily production report (PDF)
- Wheat used vs output (yield %)
- Dealer-wise sale/purchase ledger, Profit and Loss (from the Accounting module)
- Stock report of raw wheat and finished goods (PDF)
- Expense and payroll summaries
- Government vs open market purchase comparison
- Activity log on deliveries as well
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": [
        "fms_base",
        "fms_procurement",
        "fms_weighbridge",
        "fms_wheat_stock",
        "fms_cleaning",
        "fms_production",
        "fms_packaging",
        "fms_sales",
        "fms_accounting",
        "fms_hr",
        "fms_maintenance",
    ],
    "data": [
        "security/ir.model.access.csv",
        "report/fms_reports.xml",
        "views/fms_dashboard_views.xml",
        "views/purchase_report_views.xml",
        "views/fms_print_reports_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "fms_dashboard/static/src/dashboard/*",
        ],
    },
    "installable": True,
    "application": True,
}
