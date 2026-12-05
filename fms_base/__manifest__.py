{
    "name": "Flour Mill - Base (Roles, Dealers, Activity Log)",
    "version": "19.0.1.1.0",
    "category": "Manufacturing/Flour Mill",
    "summary": "Foundation for the Flour Mill Management System: user roles, dealer profile, Maund unit, activity log and the Flour Mill menu.",
    "description": """
Flour Mill - Base
=================
Phase 1 (Foundation) of the Flour Mill Management System.

Features:
- User roles (Module 15): Admin, Accountant, Kanta Operator, Production Supervisor, Sales Person, HR. Each role only sees the menus it needs.
- Activity log (Module 15): every create / change / delete on the main flour mill documents, with user, time and old/new values.
- Dealer profile on Contacts (Module 3): CNIC, business name and dealer type (Supplier / Buyer / Both).
- Maund (40 kg) and bag (10, 20, 50, 100 kg) units of measure, alongside Odoo's own kg and Ton.
- The "Flour Mill" top menu that brings all flour mill screens together.
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["base", "mail", "contacts", "uom"],
    "data": [
        "security/fms_security.xml",
        "security/ir.model.access.csv",
        "data/uom_data.xml",
        "views/res_partner_views.xml",
        "views/fms_audit_log_views.xml",
    ],
    "installable": True,
    "application": False,
}
