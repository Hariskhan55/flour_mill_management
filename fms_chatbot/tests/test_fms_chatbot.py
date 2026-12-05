from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.fms_chatbot.models.fms_chatbot import PARAM_ENABLED, PARAM_OWNER

NO_ACCESS = "do not have access"


@tagged("post_install", "-at_install", "fms", "fms_chatbot")
class TestFmsChatbot(TransactionCase):
    """The Flour Mill Chat Room with real stock, attendance and users of each role."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.bot = cls.env.ref("fms_chatbot.user_fms_chatbot")

        def user(login, *xmlids):
            return cls.env["res.users"].create({
                "name": login.replace("_", " ").title(),
                "login": login,
                "company_id": cls.company.id,
                "company_ids": [(6, 0, cls.company.ids)],
                "group_ids": [(6, 0, [cls.env.ref(x).id for x in xmlids])],
            })

        cls.owner = user("bot_owner", "fms_base.group_fms_admin")
        cls.salesman = user("bot_sales", "fms_base.group_fms_sales_person")
        cls.hr_user = user("bot_hr", "fms_base.group_fms_hr")
        cls.plain_user = user("bot_plain", "base.group_user")

        params = cls.env["ir.config_parameter"].sudo()
        params.set_param(PARAM_ENABLED, "True")
        params.set_param(PARAM_OWNER, str(cls.owner.id))

        # Wheat: 6,000 kg grade A + 4,000 kg grade B, minimum 20,000 kg
        cls.company.fms_wheat_min_qty = 20000.0
        stock_location = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        ).lot_stock_id
        wheat = cls.env.ref("fms_wheat_stock.product_wheat_raw_material").product_variant_id
        Quant = cls.env["stock.quant"]
        for name, grade, qty in (("BOT-A", "a", 6000.0), ("BOT-B", "b", 4000.0)):
            lot = cls.env["stock.lot"].create({
                "name": name, "product_id": wheat.id, "company_id": cls.company.id, "quality_grade": grade,
            })
            Quant._update_available_quantity(wheat, stock_location, qty, lot_id=lot)

        # Finished goods and bardana
        cls.atta = cls.env.ref("fms_production.product_atta")
        cls.maida = cls.env.ref("fms_production.product_maida")
        cls.bardana50 = cls.env.ref("fms_packaging.product_bardana_50")
        Quant._update_available_quantity(cls.atta, stock_location, 1500.0)
        Quant._update_available_quantity(cls.maida, stock_location, 800.0)
        Quant._update_available_quantity(cls.bardana50, stock_location, 250.0)

        # Attendance: one worker checked in today, one did not come
        Employee = cls.env["hr.employee"]
        cls.present_emp = Employee.create({"name": "Bot Present Worker", "company_id": cls.company.id})
        cls.absent_emp = Employee.create({"name": "Bot Absent Worker", "company_id": cls.company.id})
        cls.env["hr.attendance"].create({
            "employee_id": cls.present_emp.id,
            "check_in": fields.Datetime.now() - timedelta(minutes=5),
        })

    def reply(self, user, text):
        return self.env["fms.chatbot"].with_user(user).get_reply_text(text)

    # ------------------------------------------------------------------
    # Topics with sample data
    # ------------------------------------------------------------------
    def test_wheat(self):
        text = self.reply(self.owner, "wheat")
        self.assertIn("Wheat Stock", text)
        self.assertIn("Grade A: 6,000 kg (150.0 maund)", text)
        self.assertIn("Grade B: 4,000 kg (100.0 maund)", text)
        self.assertIn("below the minimum", text)
        self.assertNotIn(NO_ACCESS, text)

    def test_wheat_no_warning_above_minimum(self):
        self.company.fms_wheat_min_qty = 100.0
        self.assertNotIn("below the minimum", self.reply(self.owner, "gandum"))

    def test_roman_urdu_and_case_insensitive(self):
        for word in ("GANDUM", "Gandum!", "kitni gandum hai?"):
            self.assertIn("Grade A", self.reply(self.owner, word), word)

    def test_flour(self):
        text = self.reply(self.owner, "atta")
        self.assertIn("Finished Goods Stock", text)
        self.assertIn("%s: 1,500 kg" % self.atta.display_name, text)
        self.assertIn("%s: 800 kg" % self.maida.display_name, text)

    def test_bags(self):
        text = self.reply(self.owner, "bardana")
        self.assertIn("Bardana (Empty Bags)", text)
        self.assertIn("%s: 250" % self.bardana50.display_name, text)
        # The 10 kg bag has no stock, so the bot warns about it.
        self.assertIn("Bardana (Empty Bag) 10 kg is out of stock", text)

    def test_attendance(self):
        text = self.reply(self.owner, "hazri")
        self.assertIn("Attendance Today", text)
        present, absent = text.split("Absent:\n")
        self.assertIn("Bot Present Worker (in now)", present)
        self.assertIn("Bot Absent Worker", absent)
        self.assertNotIn("Bot Present Worker", absent)

    def test_other_topics_reuse_dashboard(self):
        for word, title in (
            ("sales", "Sales"),
            ("production", "Production Today"),
            ("dues", "Dealer Dues"),
            ("repairs", "Machine Repairs"),
            ("kanta", "Kanta Today"),
        ):
            text = self.reply(self.owner, word)
            self.assertIn(title, text, word)
            self.assertNotIn("could not read", text, word)
            self.assertNotIn(NO_ACCESS, text, word)

    def test_several_topics_in_one_message(self):
        text = self.reply(self.owner, "wheat aur atta")
        self.assertIn("Wheat Stock", text)
        self.assertIn("Finished Goods Stock", text)

    def test_help(self):
        text = self.reply(self.owner, "help")
        for word in ("wheat / gandum", "flour / atta", "bardana / bags", "attendance / hazri",
                     "sales", "production", "dues", "repairs", "kanta"):
            self.assertIn(word, text)

    def test_unknown_text(self):
        text = self.reply(self.owner, "xyz qwerty")
        self.assertIn('did not understand "xyz qwerty"', text)
        self.assertIn("wheat / gandum", text)

    def test_empty_message_gets_help(self):
        self.assertIn("what I understand", self.reply(self.owner, "   "))

    def test_switched_off(self):
        self.env["ir.config_parameter"].sudo().set_param(PARAM_ENABLED, False)
        text = self.reply(self.owner, "wheat")
        self.assertIn("switched off", text)
        self.assertNotIn("Grade A", text)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------
    def test_owner_without_role_sees_everything_allowed(self):
        """Owner and Flour Mill admins may ask every topic."""
        chatbot = self.env["fms.chatbot"].with_user(self.owner)
        self.assertTrue(all(chatbot._can_ask(intent) for intent in chatbot._get_intents()))

    def test_plain_user_denied(self):
        for word in ("wheat", "atta", "bardana", "attendance", "dues"):
            text = self.reply(self.plain_user, word)
            self.assertIn(NO_ACCESS, text, word)
            self.assertNotIn("kg", text, word)
            self.assertNotIn("Bot Present Worker", text, word)
        self.assertIn("do not have access to any Flour Mill topics", self.reply(self.plain_user, "help"))

    def test_role_limits(self):
        # Sales person: sales and finished goods yes, attendance and wheat no
        self.assertNotIn(NO_ACCESS, self.reply(self.salesman, "sales"))
        self.assertIn("1,500 kg", self.reply(self.salesman, "atta"))
        self.assertIn(NO_ACCESS, self.reply(self.salesman, "attendance"))
        self.assertIn(NO_ACCESS, self.reply(self.salesman, "wheat"))
        help_text = self.reply(self.salesman, "help")
        self.assertIn("sales / bikri", help_text)
        self.assertNotIn("attendance / hazri", help_text)
        # HR: attendance yes, dues no
        self.assertIn("Bot Present Worker", self.reply(self.hr_user, "attendance"))
        self.assertIn(NO_ACCESS, self.reply(self.hr_user, "dues"))

    # ------------------------------------------------------------------
    # Discuss integration
    # ------------------------------------------------------------------
    def _chat_with_bot(self, user):
        return self.env["discuss.channel"].with_user(user)._get_or_create_chat([self.bot.partner_id.id])

    def _last_bot_message(self, channel):
        return self.env["mail.message"].search(
            [("model", "=", "discuss.channel"), ("res_id", "=", channel.id), ("author_id", "=", self.bot.partner_id.id)],
            order="id desc", limit=1,
        )

    def test_discuss_chat_reply(self):
        channel = self._chat_with_bot(self.owner)
        channel.with_user(self.owner).message_post(
            body="<p>Gandum</p>", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        reply = self._last_bot_message(channel)
        self.assertTrue(reply)
        self.assertIn("Grade A", reply.body)

    def test_discuss_sudo_post_does_not_leak(self):
        """The web client posts as superuser; the bot must still use the
        poster's own rights."""
        channel = self._chat_with_bot(self.plain_user)
        channel.with_user(self.plain_user).sudo().message_post(
            body="wheat", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        reply = self._last_bot_message(channel)
        self.assertIn(NO_ACCESS, reply.body)
        self.assertNotIn("Grade A", reply.body)

    def test_no_reply_in_public_channel(self):
        channel = self.env["discuss.channel"].create({"name": "Bot Test Channel", "channel_type": "channel"})
        channel._add_members(partners=self.bot.partner_id | self.owner.partner_id, post_joined_message=False)
        channel.with_user(self.owner).message_post(
            body="wheat", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        self.assertFalse(self._last_bot_message(channel))

    def test_welcome_on_settings_save(self):
        new_owner = self.env["res.users"].create({
            "name": "Second Owner", "login": "bot_owner_2",
            "group_ids": [(6, 0, [self.env.ref("fms_base.group_fms_admin").id])],
        })
        settings = self.env["res.config.settings"].create(
            {"fms_chatbot_enabled": True, "fms_chatbot_owner_id": new_owner.id}
        )
        settings.execute()
        channel = self.env["fms.chatbot"]._get_owner_chat(new_owner)
        self.assertIn("Flour Mill Chat Room", self._last_bot_message(channel).body)
        # Saving again does not greet twice
        settings.execute()
        self.assertEqual(
            self.env["mail.message"].search_count(
                [("model", "=", "discuss.channel"), ("res_id", "=", channel.id),
                 ("author_id", "=", self.bot.partner_id.id)]
            ),
            1,
        )
