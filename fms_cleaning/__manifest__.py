{
    "name": "Flour Mill - Wheat Washing & Cleaning",
    "version": "19.0.1.2.0",
    "category": "Inventory",
    "summary": "Wheat washing/cleaning batches between raw stock and milling, with a cleaning process log, by-products and wastage.",
    "description": """
Flour Mill - Wheat Washing and Cleaning (Module 6)
==================================================
Tracks the washing/cleaning step after wheat is stored in the Godown and before it is milled.

- Cleaning batch: quantity washed, date and time, operator, wheat lot and its grade
- Cleaning process log: pre-cleaning, washing, tempering and second cleaning steps with time, water used and moisture before/after
- Automatic wastage quantity and wastage %
- By-products recovered from cleaning (Mamni, Refraction) go back into stock as their own products; only the rest is booked as a loss
- Stock moves: wheat moves from the Godown to the Cleaning Area, where milling takes it from
- Linked to the production (milling) batch it feeds
- Full traceability back to the purchase and the weighbridge slip through the wheat lot
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["fms_wheat_stock", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "data/fms_cleaning_sequence.xml",
        "data/stock_location_data.xml",
        "data/product_data.xml",
        "views/fms_cleaning_batch_views.xml",
    ],
    "installable": True,
    "application": True,
}
