{
    "name": "Flour Mill - Machine Maintenance",
    "version": "19.0.1.0.0",
    "category": "Manufacturing/Maintenance",
    "summary": "Mill machines, repair history, downtime and repair cost on Odoo's Maintenance app.",
    "description": """
Flour Mill - Machine Maintenance (Module 13)
============================================
Extends Odoo's standard Maintenance app.

- List of machines and their details (roller mills, chakki, cleaning, packing, generator...)
- Repair history for each machine (maintenance requests)
- Downtime tracking: when the machine stopped and restarted, hours lost
- Repair cost log: parts and labour per repair, with totals per machine
- Machine output from the production logs, and repair cost per ton produced
- A repair can be sent to Expenses (Machine Repair category) so it reaches Accounting
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["maintenance", "fms_production", "fms_accounting"],
    "data": [
        "security/ir.model.access.csv",
        "data/maintenance_data.xml",
        "views/maintenance_views.xml",
    ],
    "installable": True,
    "application": False,
}
