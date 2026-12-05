{
    "name": "Flour Mill - Wheat Stock & Godown",
    "version": "19.0.1.1.0",
    "category": "Inventory",
    "summary": "Wheat stock in the godown: stock in from purchases, stock out to production, split by quality grade, with low-stock alerts.",
    "description": """
Flour Mill - Wheat Stock and Godown (Module 5)
==============================================
Uses Odoo's standard Inventory app.

- Wheat (Raw Material) product in kg, also bought in Maund or Ton
- Godown stock location; every weighed truck becomes its own stock lot in the Godown
- Weighbridge net weight (converted to kg) and quality flow into the purchase receipt automatically
- Stock split by quality grade (A / B / C), moisture and impurity per lot
- Current wheat stock at all times
- Low-stock alert: a daily check warns the owner when wheat falls below the minimum set in Settings
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["purchase_stock", "fms_procurement", "fms_weighbridge"],
    "data": [
        "security/fms_wheat_stock_security.xml",
        "security/ir.model.access.csv",
        "data/product_category_data.xml",
        "data/product_data.xml",
        "data/stock_location_data.xml",
        "data/ir_cron_data.xml",
        "data/mail_activity_type_data.xml",
        "views/stock_lot_inherit_views.xml",
        "views/fms_weighbridge_entry_inherit_views.xml",
        "views/stock_quant_views.xml",
        "views/res_config_settings_views.xml",
        "views/fms_wheat_stock_menus.xml",
    ],
    "installable": True,
    "application": False,
}
