{
    "name": "Flour Mill - Wheat Procurement",
    "version": "19.0.1.2.0",
    "category": "Purchase",
    "summary": "Wheat purchases from local dealers, Punjab and Sindh wholesalers, and Government quota on standard Purchase Orders.",
    "description": """
Flour Mill - Wheat Procurement (Module 1)
=========================================
Extends Odoo's standard Purchase app.

- Supplier type on the dealer and the purchase: Local Dealer, Punjab Wholesaler, Sindh Wholesaler, Government
- Government quota details: release order number and date, government godown, quota quantity and fixed rate (applied to the order lines automatically)
- Payment status on every purchase: Paid, Partial or Credit, read from the real vendor bills
- Advance payment tracking: advances are real Accounting payments linked to the purchase
- Expected wheat quality (moisture, impurity, grade) on the purchase
""",
    "author": "Harisdev",
    "depends": ["purchase", "fms_base"],
    "data": [
        "security/fms_procurement_security.xml",
        "security/ir.model.access.csv",
        "views/res_partner_inherit_views.xml",
        "views/purchase_order_inherit_views.xml",
        "views/account_payment_inherit_views.xml",
        "views/fms_procurement_menus.xml",
    ],
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
