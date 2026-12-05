{
    "name": "Flour Mill - Production (Milling)",
    "version": "19.0.1.2.0",
    "category": "Manufacturing",
    "summary": "Wheat milling into Atta, Maida, Suji, Chokar and all by-products, with hourly/shift production logs by machine, yield % and wastage.",
    "description": """
Flour Mill - Production / Milling (Module 7, core module)
=========================================================
Turns clean wheat into every wheat-based product using Odoo's standard Manufacturing app.

- Products: Atta, Fine/Chakki Atta, Maida, Suji (fine and coarse), Chokar, Chokar Barreek, Chokar Moti, Dalia/Lapsi, Kal, Wheat Germ, Wanda (mixed feed), plus Mamni and Refraction from cleaning. Names can be changed per mill.
- Bills of Materials for the roller-mill run, the chakki run, dalia and the Wanda feed blend, with cost shares for a real profit per product
- Manufacturing Orders take wheat from the Cleaning Area and put finished goods in the Finished Goods Store; each milling batch is a lot, for traceability from kanta to sale
- Hourly or per-shift Production Log: wheat input and each product's output, by machine, shift and operator
- Automatic yield % and wastage, per log and per Manufacturing Order
- One-click "Apply Production Logs" puts the logged quantities on the Manufacturing Order (no double entry)
- Linked to the cleaning batches that fed the milling
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["mrp", "maintenance", "hr", "fms_cleaning"],
    "data": [
        "security/fms_production_security.xml",
        "security/ir.model.access.csv",
        "data/fms_production_log_sequence.xml",
        "data/product_category_data.xml",
        "data/product_data.xml",
        "data/stock_location_data.xml",
        "data/mrp_bom_data.xml",
        "data/mrp_config_data.xml",
        "views/fms_production_log_views.xml",
        "views/mrp_production_inherit_views.xml",
        "views/fms_cleaning_batch_inherit_views.xml",
        "views/fms_production_menus.xml",
    ],
    "installable": True,
    "application": False,
}
