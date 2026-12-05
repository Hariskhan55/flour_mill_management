{
    "name": "Flour Mill - Vehicle Weighbridge (Kanta)",
    "version": "19.0.1.2.0",
    "category": "Purchase",
    "summary": "Records vehicle gross/tare/net weight for wheat purchases at the mill's weighbridge (kanta).",
    "description": """
Flour Mill - Vehicle Weighbridge (Kanta)
=========================================
Adds a Weighbridge Entry model linked to Purchase Orders, so every wheat-carrying
vehicle can be weighed on arrival (gross weight) and departure (tare weight), with
the net weight calculated automatically.

Features:
- Weighbridge (Kanta) Entry linked to a Purchase Order and its supplier
- Gross / Tare / Net weight in kg, Maund or Ton, net weight calculated automatically
- Date and time of both weighings (arrival with load, departure empty)
- Quality check of each truck: moisture %, impurity %, grade
- Vehicle number, driver details and kanta operator recorded
- Printable weighbridge slip
- Smart button on the Purchase Order form showing linked weighbridge entries
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["purchase", "mail", "fms_base", "fms_procurement"],
    "data": [
        "security/ir.model.access.csv",
        "data/fms_weighbridge_sequence.xml",
        "report/weighbridge_slip_report.xml",
        "report/weighbridge_slip_template.xml",
        "views/fms_weighbridge_entry_views.xml",
        "views/purchase_order_inherit_views.xml",
    ],
    "installable": True,
    "application": True,
}
