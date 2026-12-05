from lxml import etree

from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import datetime, dateutil, safe_eval, time

_ROLES = {
    "kanta": "fms_base.group_fms_kanta_operator",
    "production": "fms_base.group_fms_production_supervisor",
    "sales": "fms_base.group_fms_sales_person",
    "accountant": "fms_base.group_fms_accountant",
    "hr": "fms_base.group_fms_hr",
    "admin": "fms_base.group_fms_admin",
}


@tagged("post_install", "-at_install", "fms")
class TestFlourMillRoleMenus(TransactionCase):
    """Every role opens every Flour Mill menu it can see, the way the web
    client does: load the views, read the list and start a new record.
    Catches access errors and broken views before a user meets them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        if not cls.company.chart_template:
            cls.env["account.chart.template"].try_loading(
                "pk", company=cls.company, install_demo=False
            )
        cls.users = {}
        for role, xmlid in _ROLES.items():
            user = cls.env["res.users"].create(
                {
                    "name": f"FMS {role}",
                    "login": f"fms_{role}_smoke",
                    "company_id": cls.company.id,
                    "company_ids": [(6, 0, cls.company.ids)],
                    "group_ids": [(6, 0, [cls.env.ref(xmlid).id])],
                }
            )
            cls.env["hr.employee"].create({"name": user.name, "user_id": user.id})
            cls.users[role] = user

    def _eval_context(self, user):
        return {
            "uid": user.id,
            "user": user,
            "context": {},
            "allowed_company_ids": [self.company.id],
            "active_id": False,
            "active_ids": [],
            "active_model": False,
            "time": time,
            "datetime": datetime,
            "relativedelta": dateutil.relativedelta.relativedelta,
            "context_today": datetime.date.today,
            "current_date": time.strftime("%Y-%m-%d"),
        }

    def _visible_menus(self, user):
        """Menus the web client shows: visible, and every parent visible too.

        Flour mill screens live partly under Odoo's own Purchase, Sales,
        Accounting, Inventory, Manufacturing, Employees, Maintenance and
        Contacts menus, and partly under the mill's own apps, so they are
        collected by the module that declares them rather than by one parent.
        """
        Menu = self.env["ir.ui.menu"].with_user(user)
        fms_menu_ids = set(
            self.env["ir.model.data"]
            .search([("model", "=", "ir.ui.menu"), ("module", "=like", r"fms\_%")])
            .mapped("res_id")
        )
        visible = Menu._visible_menu_ids()
        return Menu.browse(sorted(fms_menu_ids & set(visible))).filtered(
            lambda m: m.action
            and all(int(i) in visible for i in m.parent_path.strip("/").split("/"))
        )

    def _open_window_action(self, user, action):
        values = action.sudo().read()[0]
        eval_ctx = self._eval_context(user)
        ctx = safe_eval(values.get("context") or "{}", eval_ctx)
        ctx = {k: v for k, v in ctx.items() if not k.startswith("search_default_")}
        domain = safe_eval(values.get("domain") or "[]", dict(eval_ctx, context=ctx))
        Model = self.env[values["res_model"]].with_user(user).with_context(ctx)
        modes = values["view_mode"].split(",")
        view_ids = dict((mode, view_id) for view_id, mode in values.get("views") or [])
        views = [[view_ids.get(mode, False), mode] for mode in modes]
        views.append([values.get("search_view_id") and values["search_view_id"][0], "search"])
        if "form" not in modes:
            views.append([False, "form"])
        result = Model.get_views(views, {"load_filters": True, "toolbar": True})
        for mode in ("list", "kanban"):
            if mode in modes:
                Model.web_search_read(domain, self._view_spec(result, mode), limit=40)
        if set(modes) & {"pivot", "graph"}:
            Model.formatted_read_group(domain, [], ["__count"])
        if "form" in modes and Model.has_access("create"):
            Model.onchange({}, [], self._view_spec(result, "form"))

    def _view_spec(self, result, mode):
        """The fields of the view itself, not of its embedded sub-views."""
        arch = etree.fromstring(result["views"][mode]["arch"])
        return {
            node.get("name"): {}
            for node in arch.iter("field")
            if not any(parent.tag in ("field", "groupby") for parent in node.iterancestors())
        }

    def test_every_role_opens_every_menu(self):
        errors = []
        opened = 0
        for role, user in self.users.items():
            menus = self._visible_menus(user)
            self.assertTrue(menus, f"{role} sees no Flour Mill menu")
            for menu in menus:
                action = menu.sudo().action
                label = f"{role} > {menu.complete_name} ({action._name})"
                try:
                    with self.env.cr.savepoint():
                        if action._name == "ir.actions.act_window":
                            self._open_window_action(user, action)
                        elif action._name == "ir.actions.client" and action.tag == "fms_dashboard":
                            self.env["fms.dashboard"].with_user(user).get_dashboard_data()
                        opened += 1
                except Exception as e:  # noqa: BLE001 - collect them all
                    errors.append(f"{label}: {type(e).__name__}: {e}")
        self.assertFalse(errors, "\n" + "\n".join(errors))
        self.assertGreater(opened, 50)

    def test_roles_see_only_their_menus(self):
        """A role reaches its own flour mill screens and no one else's."""

        def menus(role):
            return set(self._visible_menus(self.users[role]).mapped("complete_name"))

        def sees(role, xmlid):
            menu = self.env.ref(xmlid)
            return menu.complete_name in menus(role)

        # The kanta operator only weighs trucks: its own Kanta app, and the
        # dealers it weighs the wheat for, in Odoo's Contacts.
        self.assertEqual(
            menus("kanta"),
            {
                self.env.ref("fms_weighbridge.menu_fms_weighbridge_entry").complete_name,
                self.env.ref("fms_base.menu_fms_dealers").complete_name,
            },
        )

        # Sales keeps out of payroll and the books.
        self.assertTrue(sees("sales", "fms_sales.menu_fms_deliveries"))
        self.assertFalse(sees("sales", "fms_hr.menu_fms_payslip_generate"))
        self.assertFalse(sees("sales", "fms_accounting.menu_fms_cash_book"))

        # Production keeps out of the books.
        self.assertTrue(sees("production", "fms_production.menu_fms_milling_orders"))
        self.assertFalse(sees("production", "fms_accounting.menu_fms_cash_book"))

        # The accountant keeps the books and reads production and payroll, but
        # the activity log stays with the owner.
        self.assertTrue(sees("accountant", "fms_accounting.menu_fms_cash_book"))
        self.assertTrue(sees("accountant", "fms_dashboard.menu_fms_report_yield"))
        self.assertTrue(sees("accountant", "fms_hr.menu_fms_report_payroll"))
        self.assertFalse(sees("accountant", "fms_dashboard.menu_fms_audit_log"))

        # HR keeps to the staff screens.
        self.assertTrue(sees("hr", "fms_hr.menu_fms_payslip_generate"))
        self.assertFalse(sees("hr", "fms_accounting.menu_fms_cash_book"))

        # The owner sees everything, the activity log included.
        self.assertTrue(sees("admin", "fms_dashboard.menu_fms_audit_log"))
        self.assertTrue(sees("admin", "fms_dashboard.menu_fms_dashboard"))

    def test_only_mill_only_screens_get_their_own_app(self):
        """Whatever Odoo already has an app for stays in that app. What it has
        no app for -- the kanta, the washing, the bagging, payroll, zakat and
        the owner's dashboard -- gets its own icon in the apps grid."""
        expected = {
            "fms_dashboard.menu_fms_root",
            "fms_weighbridge.menu_fms_kanta_root",
            "fms_cleaning.menu_fms_cleaning_root",
            "fms_packaging.menu_fms_packing_root",
            "fms_hr.menu_fms_payroll_root",
            "fms_accounting.menu_fms_zakat_root",
        }
        roots = self.env["ir.ui.menu"].search([("parent_id", "=", False)])
        found = set()
        for menu in roots:
            xmlid = menu.get_external_id().get(menu.id) or ""
            if xmlid.startswith("fms_"):
                found.add(xmlid)
        self.assertEqual(found, expected)
        for xmlid in expected:
            self.assertTrue(
                self.env.ref(xmlid).web_icon,
                f"{xmlid} would sit in the apps grid without an icon",
            )

    def test_no_screen_is_reachable_from_two_menus(self):
        """One screen, one menu: nothing is repeated in two different apps."""
        menus = self.env["ir.ui.menu"].browse(
            self.env["ir.model.data"]
            .search([("model", "=", "ir.ui.menu"), ("module", "=like", r"fms\_%")])
            .mapped("res_id")
        )
        by_action = {}
        for menu in menus:
            if menu.action:
                by_action.setdefault(menu.action, []).append(menu.complete_name)
        repeated = {
            action.name: names for action, names in by_action.items() if len(names) > 1
        }
        self.assertFalse(repeated, f"screens reachable from two menus: {repeated}")
