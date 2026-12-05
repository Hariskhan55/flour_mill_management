{
    "name": "Flour Mill - Staff & Payroll",
    "version": "19.0.1.2.0",
    "category": "Human Resources",
    "summary": "Employee CNIC, salary advances, and a simple monthly payslip for the flour mill.",
    "description": """
Flour Mill - Staff & Payroll
===============================
Extends Odoo's standard Employees app, and adds a simple custom payslip,
since Odoo Community Edition does not include a Payroll app (Payroll is an
Enterprise-only feature; this was verified directly against the Odoo 19
Community source code before building this module).

Features (Module 11):
- Employee profile: name, role (job position), CNIC, contact (standard Employees app plus CNIC)
- Attendance with Odoo's Attendances app; payslips count working days, days present and days absent
- Salary Advance / Loan tracking with a running balance per employee; the advance given is posted to Accounting
- Monthly payslip: basic salary (from the employee), allowances, overtime, optional absence cut, other deductions and advance recovery, with an automatic net salary
- Generate all payslips of a month in one click
- Payroll posted to Accounting: salary expense and salaries payable on confirm, cash/bank payment when paid
- Printable monthly salary slip and payroll summary

IMPORTANT - Please read before using in production:
This module does NOT include Pakistan income tax slabs, EOBI, or Provident
Fund calculation rules. Odoo has no official Pakistan payroll localization,
and tax/EOBI rates need to be confirmed with your own accountant, since
they change and carry legal/compliance weight. Until those rates are
confirmed, use the payslip's "Other Deductions" field to enter any such
amounts manually. This module deliberately does not guess or hard-code
those figures.
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["hr", "hr_attendance", "account", "fms_base"],
    "data": [
        "security/fms_hr_security.xml",
        "security/ir.model.access.csv",
        "data/fms_salary_advance_sequence.xml",
        "data/fms_payslip_sequence.xml",
        "report/fms_payslip_report.xml",
        "report/fms_payslip_report_template.xml",
        "views/hr_employee_inherit_views.xml",
        "views/fms_salary_advance_views.xml",
        "views/fms_payslip_views.xml",
        "views/fms_payslip_generate_views.xml",
        "views/fms_hr_menus.xml",
    ],
    "installable": True,
    "application": True,
}
