{
    "name": "Flour Mill - Finished Goods & Packaging",
    "version": "19.0.1.1.0",
    "category": "Manufacturing",
    "summary": "Pack finished goods into 10, 20, 50 and 100 kg bags, consume bardana (empty bags) from stock and track packaging cost per bag.",
    "description": """
Flour Mill - Finished Goods and Packaging (Module 8)
====================================================
- Bag sizes 10 kg, 20 kg, 50 kg and 100 kg: finished products can be sold in bags directly, the stock stays in kg
- Bardana (empty bag) products for each size, bought and stocked with Odoo Purchase and Inventory
- Packing Order: product, bag size and number of bags; confirming it takes the empty bags out of stock
- Packaging cost tracked per bag (bag price plus stitching/labour), per packing order and per kg
- Finished goods: stock in from production, stock out on sale (standard Inventory)
- Packing report by product and bag size
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["fms_production"],
    "data": [
        "security/ir.model.access.csv",
        "data/fms_packing_sequence.xml",
        "data/product_data.xml",
        "views/product_template_views.xml",
        "views/fms_packing_order_views.xml",
    ],
    "installable": True,
    "application": True,
}
