{
    "name": "Flour Mill - Payments, Accounting & Expenses",
    "version": "19.0.1.4.0",
    "category": "Accounting",
    "summary": "Payments by cash/bank/cheque/online, dealer ledger and outstanding, Profit & Loss, cash and bank book, Zakat, taxes and daily expenses on standard Odoo Accounting.",
    "description": """
Flour Mill - Payments, Accounting and Expenses (Modules 3, 4, 10 and 12)
========================================================================
Uses Odoo's standard Accounting and Expenses apps; no separate books to keep in sync.

- Payments (Module 4): Cash, Bank Transfer, Cheque (number, date, bank) or Online; linked to the invoice or bill they pay, partial payments, automatic printable payment receipts
- Dealer ledger (Module 3): every debit and credit of a dealer with running balance, on screen or PDF
- Dealer outstanding and overdue ageing report (Module 3), for credit control
- Accounting and Finance (Module 10): purchase and sale ledgers, expense ledger, Profit and Loss statement, Cash Book and Bank Book, tax records, and yearly Zakat records posted to Accounting
- Daily expenses (Module 12): kitchen, daily petty expense, machine repair, electricity bill, transport, labour and other, entered daily and reported by category and month
- Payment terms: 15 and 30 days credit
- Optional wastage accounting setup for wheat cleaning losses
- Pakistan ready: installs the Pakistan chart of accounts and taxes (l10n_pk), PKR currency, a Cash journal and Pakistan time (Asia/Karachi), while the company has no accounting entries yet
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["account", "l10n_pk", "hr_expense", "fms_sales"],
    "data": [
        "security/fms_accounting_security.xml",
        "security/ir.model.access.csv",
        "data/payment_terms_data.xml",
        "data/expense_categories_data.xml",
        "report/fms_accounting_reports.xml",
        "views/fms_accounting_setup_wizard_views.xml",
        "views/account_payment_views.xml",
        "views/fms_report_wizard_views.xml",
        "views/fms_dealer_outstanding_views.xml",
        "views/fms_zakat_views.xml",
        "views/fms_accounting_menus.xml",
    ],
    "post_init_hook": "_fms_post_init",
    "installable": True,
    "application": True,
}
