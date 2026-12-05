{
    "name": "Flour Mill - Sales Management",
    "version": "19.0.1.2.0",
    "category": "Sales",
    "summary": "Dealer sales on standard Sales Orders: bags, payment method and status, invoices, bilty and profit per product.",
    "description": """
Flour Mill - Sales Management (Module 9)
========================================
Extends Odoo's standard Sales app.

- Sale record: dealer, product, quantity, rate, total (standard Sales Order)
- Sell in kg or in 10 / 20 / 50 / 100 kg bags, with the number of bags on every line
- Payment method (Cash, Bank Transfer, Cheque, Online or Credit) and automatic payment status (Paid / Partially Paid / Not Paid) from the real invoices
- Invoice (standard) and Bilty (goods consignment note) printed from the delivery: bilty number, transporter, vehicle, driver, freight
- Credit sales go to the dealer ledger automatically through Accounting
- Profit per product (sales margin), using the cost of each product from milling
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": [
        "sale_management",
        "sale_stock",
        "sale_margin",
        "fms_procurement",
        "fms_production",
    ],
    "data": [
        "security/fms_sales_security.xml",
        "security/ir.model.access.csv",
        "data/fms_bilty_sequence.xml",
        "report/bilty_report.xml",
        "report/bilty_report_template.xml",
        "views/sale_order_inherit_views.xml",
        "views/stock_picking_inherit_views.xml",
        "views/fms_sales_menus.xml",
    ],
    "installable": True,
    "application": False,
}
