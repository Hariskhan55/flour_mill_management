"""Flour Mill Chat Room: a small, rule based chat bot for the mill owner.

How a message flows
-------------------
1. The owner writes in the private Discuss chat with "Flour Mill Chat Room".
2. ``discuss.channel._message_post_after_hook`` (see discuss_channel.py)
   hands the message to :meth:`FmsChatbot._handle_channel_message`.
3. :meth:`FmsChatbot.get_reply` turns the text into a list of *answers*.
   It knows nothing about Discuss, so another connector (WhatsApp,
   Telegram, an AI layer...) can call it with plain text later.
4. The answers are rendered to HTML and posted back by the bot.

Adding a topic
--------------
Add one :class:`ChatIntent` to ``INTENTS`` (or extend ``_get_intents`` from
another module) and write the ``_intent_<key>`` handler that returns an
answer dict ``{"title": str, "lines": [str], "warnings": [str]}``.
"""

import logging
import re
from dataclasses import dataclass

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import format_amount, formatLang, html2plaintext

_logger = logging.getLogger(__name__)

PARAM_ENABLED = "fms_chatbot.enabled"
PARAM_OWNER = "fms_chatbot.owner_user_id"
BOT_USER_XMLID = "fms_chatbot.user_fms_chatbot"
ADMIN_GROUP_XMLID = "fms_base.group_fms_admin"

KG_PER_MAUND = 40.0
MAX_NAMES = 30  # longest list of names (employees, repairs) shown in one reply


@dataclass(frozen=True)
class ChatIntent:
    """One topic the bot understands.

    :param key: technical name; the handler is ``_intent_<key>``
    :param keywords: lower-case words (English, Roman Urdu, Urdu) that select it
    :param groups: xmlids of the Flour Mill roles that may ask it; an empty
        tuple means every internal user. The owner and Flour Mill admins may
        always ask every topic.
    :param label: what the topic is called in replies
    :param description: one line for the help reply
    """

    key: str
    keywords: tuple
    groups: tuple
    label: str
    description: str


# The single list of everything the bot understands. Order matters only for
# the order of the help reply and of the answers to a multi-topic message.
INTENTS = (
    ChatIntent(
        key="wheat",
        keywords=("wheat", "gandum", "gandam", "gehun", "gehoon", "kanak", "گندم"),
        groups=("fms_base.group_fms_production_supervisor", "fms_base.group_fms_accountant"),
        label="Wheat Stock",
        description="wheat / gandum: wheat in the godown by quality grade",
    ),
    ChatIntent(
        key="flour",
        keywords=("flour", "atta", "aata", "maida", "suji", "sooji", "chokar", "finished", "آٹا"),
        groups=(
            "fms_base.group_fms_production_supervisor",
            "fms_base.group_fms_accountant",
            "fms_base.group_fms_sales_person",
        ),
        label="Finished Goods Stock",
        description="flour / atta: stock of Atta, Maida, Suji, Chokar and other products",
    ),
    ChatIntent(
        key="bags",
        keywords=("bardana", "bag", "bags", "bori", "boriyan", "borian", "packaging", "باردانہ"),
        groups=("fms_base.group_fms_production_supervisor", "fms_base.group_fms_accountant"),
        label="Bardana (Empty Bags)",
        description="bardana / bags: empty bag stock for each bag size",
    ),
    ChatIntent(
        key="attendance",
        keywords=("attendance", "hazri", "haziri", "hazari", "haazri", "present", "absent", "staff", "حاضری"),
        groups=("fms_base.group_fms_hr",),
        label="Attendance Today",
        description="attendance / hazri: who is present and absent today",
    ),
    ChatIntent(
        key="sales",
        keywords=("sales", "sale", "sold", "bikri", "farokht", "فروخت"),
        groups=("fms_base.group_fms_sales_person", "fms_base.group_fms_accountant"),
        label="Sales",
        description="sales / bikri: confirmed sales today and this month",
    ),
    ChatIntent(
        key="production",
        keywords=("production", "yield", "output", "milling", "pisai", "peesai", "پیداوار"),
        groups=("fms_base.group_fms_production_supervisor",),
        label="Production Today",
        description="production / pisai: today's wheat used, output and yield",
    ),
    ChatIntent(
        key="dues",
        keywords=("dues", "due", "receivable", "receivables", "overdue", "outstanding",
                  "udhaar", "udhar", "baqaya", "wasooli", "ادھار"),
        groups=("fms_base.group_fms_accountant",),
        label="Dealer Dues",
        description="dues / udhaar: what dealers owe us and what is overdue",
    ),
    ChatIntent(
        key="repairs",
        keywords=("repairs", "repair", "maintenance", "machine", "machines", "marammat", "kharabi", "breakdown"),
        groups=("fms_base.group_fms_production_supervisor",),
        label="Machine Repairs",
        description="repairs / marammat: open machine repairs",
    ),
    ChatIntent(
        key="kanta",
        keywords=("kanta", "weighbridge", "truck", "trucks", "کانٹا"),
        groups=("fms_base.group_fms_kanta_operator",),
        label="Kanta Today",
        description="kanta / trucks: trucks weighed and wheat received today",
    ),
)

HELP_KEYWORDS = frozenset(("help", "madad", "commands", "command", "menu", "hi", "hello",
                           "salam", "assalam", "aoa", "مدد"))


class FmsChatbot(models.AbstractModel):
    """Reply logic of the Flour Mill Chat Room.

    Every public method works with ``self.env.user`` as the person asking and
    reads data with that user's own access rights (never as superuser), so a
    user can only get figures they could also open in the app.
    """

    _name = "fms.chatbot"
    _description = "Flour Mill Chat Bot"

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    @api.model
    def _get_intents(self):
        """Topics the bot understands. Override and extend to add topics."""
        return list(INTENTS)

    @api.model
    def _is_enabled(self):
        return bool(self.env["ir.config_parameter"].sudo().get_param(PARAM_ENABLED))

    @api.model
    def _get_owner(self):
        owner_id = self.env["ir.config_parameter"].sudo().get_param(PARAM_OWNER)
        if not owner_id or not str(owner_id).isdigit():
            return self.env["res.users"]
        return self.env["res.users"].sudo().browse(int(owner_id)).exists()

    @api.model
    def _get_bot_user(self):
        return self.env.ref(BOT_USER_XMLID, raise_if_not_found=False) or self.env["res.users"]

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    @api.model
    def _is_full_access(self):
        """The configured owner and the Flour Mill admins see every topic."""
        user = self.env.user
        return user == self._get_owner() or user.has_group(ADMIN_GROUP_XMLID)

    @api.model
    def _can_ask(self, intent):
        user = self.env.user
        if user.share:
            return False
        if not intent.groups or self._is_full_access():
            return True
        return any(user.has_group(xmlid) for xmlid in intent.groups)

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------
    @api.model
    def get_reply(self, text):
        """Answer a chat message.

        Transport independent: takes the plain text the user wrote and
        returns a list of answer dicts ``{"title", "lines", "warnings"}``.
        Use :meth:`_render_html` or :meth:`_render_text` to display them.
        """
        if not self._is_enabled():
            return [self._answer(
                self.env._("Flour Mill Chat Room is switched off"),
                [self.env._("Ask your administrator to switch it on in Settings > General Settings > Flour Mill Chat.")],
            )]
        words = self._tokenize(text)
        intents = self._get_intents()
        if not words or words & HELP_KEYWORDS:
            return [self._help_answer(intents)]
        matched = [intent for intent in intents if words & set(intent.keywords)]
        if not matched:
            return [self._unknown_answer(text, intents)]
        return [self._run_intent(intent) for intent in matched]

    @api.model
    def get_reply_text(self, text):
        """Plain-text reply, for connectors without HTML (SMS, WhatsApp...)."""
        return self._render_text(self.get_reply(text))

    @api.model
    def _handle_channel_message(self, channel, message, msg_vals):
        """Called after every message posted in a Discuss channel.

        Answers only when a real internal user writes a normal comment in a
        private chat ("chat" channel, exactly two members) with the bot. The
        web client posts messages as superuser, so the reply is computed with
        ``sudo(False)`` to apply the user's own access rights.
        """
        if channel.channel_type != "chat" or msg_vals.get("message_type") != "comment":
            return
        bot_partner = self._get_bot_user().partner_id
        if not bot_partner or msg_vals.get("author_id") == bot_partner.id:
            return  # bot not installed yet, or the bot's own reply
        # sudo: discuss.channel.member - only checking who is in the chat
        if bot_partner not in channel.sudo().channel_member_ids.partner_id:
            return
        user = self.env.user
        if user.share or msg_vals.get("author_id") != user.partner_id.id:
            return  # guests, portal users, or a message posted on someone's behalf
        text = html2plaintext(msg_vals.get("body") or "")
        answers = self.sudo(False).get_reply(text)
        # sudo: discuss.channel - the bot posts its answer as itself, like OdooBot
        channel.sudo().message_post(
            author_id=bot_partner.id,
            body=self._render_html(answers),
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            silent=True,
        )

    # ------------------------------------------------------------------
    # Parsing and dispatch
    # ------------------------------------------------------------------
    @staticmethod
    def _tokenize(text):
        """Lower-case words of the message; keywords match whole words only."""
        return set(re.findall(r"\w+", (text or "").lower()))

    @api.model
    def _run_intent(self, intent):
        """Run one handler with permission check and error isolation."""
        if not self._can_ask(intent):
            return self._answer(
                intent.label,
                [self.env._("Sorry, you do not have access to this information. Please ask the mill owner.")],
            )
        handler = getattr(self, "_intent_%s" % intent.key)
        try:
            # A savepoint keeps the user's own message saved even if the
            # handler fails half way through a query.
            with self.env.cr.savepoint():
                answer = handler()
        except AccessError:
            return self._answer(
                intent.label,
                [self.env._("Sorry, you do not have access to this information. Please ask the mill owner.")],
            )
        except Exception:
            _logger.exception("Flour Mill Chat Room failed to answer topic %s", intent.key)
            return self._answer(
                intent.label,
                [self.env._("Sorry, I could not read this information right now. Please try again later.")],
            )
        answer.setdefault("title", intent.label)
        return answer

    # ------------------------------------------------------------------
    # Fixed replies
    # ------------------------------------------------------------------
    @api.model
    def _command_lines(self, intents):
        return ["• %s" % intent.description for intent in intents if self._can_ask(intent)]

    @api.model
    def _help_answer(self, intents):
        lines = self._command_lines(intents)
        if not lines:
            return self._answer(
                self.env._("Flour Mill Chat Room"),
                [self.env._("You do not have access to any Flour Mill topics yet. Please ask the mill owner.")],
            )
        return self._answer(
            self.env._("Flour Mill Chat Room - what I understand"),
            [self.env._("Send one word (English or Roman Urdu):")] + lines
            + [self.env._("You can ask more than one, e.g. \"wheat atta bardana\".")],
        )

    @api.model
    def _unknown_answer(self, text, intents):
        snippet = (text or "").strip()[:60]
        lines = [self.env._("Sorry, I did not understand \"%(text)s\".", text=snippet)]
        commands = self._command_lines(intents)
        if commands:
            lines += [self.env._("Try one of these:")] + commands + [self.env._("Send \"help\" any time to see this list.")]
        else:
            lines.append(self.env._("You do not have access to any Flour Mill topics yet. Please ask the mill owner."))
        return self._answer(self.env._("Flour Mill Chat Room"), lines)

    # ------------------------------------------------------------------
    # Topic handlers (each returns an answer dict)
    # ------------------------------------------------------------------
    def _dashboard(self):
        """The dashboard model, so the bot shows exactly the dashboard figures."""
        return self.env["fms.dashboard"]

    def _today(self):
        today = fields.Date.context_today(self)
        return today, today.replace(day=1)

    def _intent_wheat(self):
        company = self.env.company
        data = self._dashboard()._stock_block(company)
        total, minimum = data["wheat_stock_kg"], data["wheat_min_kg"]
        lines = [self.env._("Total on hand: %(qty)s", qty=self._fmt_qty(total))]
        for grade in data["wheat_by_grade"]:
            label = grade["label"] if grade["label"] == "Not graded" else "Grade %s" % grade["label"]
            lines.append("• %s: %s" % (label, self._fmt_qty(grade["qty"])))
        warnings = []
        if minimum:
            lines.append(self.env._("Minimum set: %(qty)s", qty=self._fmt_qty(minimum)))
            if total < minimum:
                warnings.append(self.env._(
                    "Wheat is below the minimum by %(qty)s. Buy wheat so production does not stop.",
                    qty=self._fmt_qty(minimum - total),
                ))
        return self._answer(None, lines, warnings)

    def _intent_flour(self):
        data = self._dashboard()._stock_block(self.env.company)
        items = data["finished_stock"]
        if not items:
            return self._answer(None, [self.env._("No finished goods in stock.")])
        lines = ["• %s: %s" % (item["product"], self._fmt_qty(item["qty"])) for item in items]
        lines.append(self.env._("Total: %(qty)s", qty=self._fmt_qty(sum(item["qty"] for item in items))))
        return self._answer(None, lines)

    def _intent_bags(self):
        company = self.env.company
        products = self.env["product.product"].search(
            [("fms_bag_uom_id", "!=", False)], order="name"
        )
        if not products:
            return self._answer(None, [self.env._("No bardana (empty bag) products are set up.")])
        groups = self.env["stock.quant"]._read_group(
            [
                ("company_id", "=", company.id),
                ("location_id.usage", "=", "internal"),
                ("product_id", "in", products.ids),
            ],
            groupby=["product_id"],
            aggregates=["quantity:sum"],
        )
        on_hand = {product: qty for product, qty in groups}
        lines, warnings = [], []
        for product in products:
            qty = on_hand.get(product, 0.0)
            lines.append("• %s: %s %s" % (product.display_name, formatLang(self.env, qty, digits=0), product.uom_id.name))
            if qty <= 0:
                warnings.append(self.env._("%(product)s is out of stock.", product=product.display_name))
        return self._answer(None, lines, warnings)

    def _intent_attendance(self):
        company = self.env.company
        today, _month_start = self._today()
        start, end = self._dashboard()._local_day_bounds(today)
        employees = self.env["hr.employee"].search([("company_id", "=", company.id)], order="name")
        attendances = self.env["hr.attendance"].search(
            [("employee_id", "in", employees.ids), ("check_in", ">=", start), ("check_in", "<", end)]
        )
        present = attendances.employee_id
        absent = employees - present
        still_in = attendances.filtered(lambda att: not att.check_out).employee_id
        lines = [self.env._(
            "Present: %(present)s of %(total)s, absent: %(absent)s",
            present=len(present), total=len(employees), absent=len(absent),
        )]
        if present:
            lines.append(self.env._("Present:"))
            lines += [
                "• %s%s" % (emp.name, self.env._(" (in now)") if emp in still_in else "")
                for emp in present.sorted("name")[:MAX_NAMES]
            ]
        if absent:
            lines.append(self.env._("Absent:"))
            lines += ["• %s" % emp.name for emp in absent[:MAX_NAMES]]
        if max(len(present), len(absent)) > MAX_NAMES:
            lines.append(self.env._("(list shortened, see the Attendances app for everyone)"))
        return self._answer(None, lines)

    def _intent_sales(self):
        company = self.env.company
        today, month_start = self._today()
        data = self._dashboard()._sales_block(company, today, month_start)
        return self._answer(None, [
            self.env._("Today: %(amount)s", amount=self._fmt_amount(data["sales_today"])),
            self.env._("This month: %(amount)s", amount=self._fmt_amount(data["sales_month"])),
            self.env._("Orders still to deliver: %(count)s", count=data["sales_to_deliver"]),
        ])

    def _intent_production(self):
        company = self.env.company
        today, month_start = self._today()
        data = self._dashboard()._production_block(company, today, month_start)
        day, month = data["production_today"], data["production_month"]
        if not day["wheat"] and not day["output"]:
            lines = [self.env._("No production logged today yet.")]
        else:
            lines = [
                self.env._("Wheat used: %(qty)s", qty=self._fmt_qty(day["wheat"])),
                self.env._("Output: %(qty)s", qty=self._fmt_qty(day["output"])),
                self.env._("Wastage: %(qty)s", qty=self._fmt_qty(day["wastage"])),
                self.env._("Yield: %(pct)s%%", pct=formatLang(self.env, day["yield"], digits=1)),
            ]
            lines += [
                "• %s: %s" % (item["product"], self._fmt_qty(item["qty"]))
                for item in data["production_today_by_product"]
            ]
        lines.append(self.env._("This month's yield: %(pct)s%%", pct=formatLang(self.env, month["yield"], digits=1)))
        lines.append(self.env._("Open milling batches: %(count)s", count=data["open_milling_batches"]))
        warnings = []
        if month["yield"] and day["yield"] and day["yield"] < month["yield"] - 3:
            warnings.append(self.env._("Today's yield is more than 3 points below this month's average."))
        return self._answer(None, lines, warnings)

    def _intent_dues(self):
        today, month_start = self._today()
        data = self._dashboard()._finance_block(self.env.company, month_start)
        lines = [
            self.env._("Dealers owe us: %(amount)s", amount=self._fmt_amount(data["receivable"])),
            self.env._("Overdue: %(amount)s", amount=self._fmt_amount(data["overdue"])),
            self.env._("We owe suppliers: %(amount)s", amount=self._fmt_amount(data["payable"])),
        ]
        if data["top_overdue"]:
            lines.append(self.env._("Top overdue dealers:"))
            lines += [
                self.env._("• %(dealer)s: %(amount)s (due since %(date)s)",
                           dealer=row["partner"], amount=self._fmt_amount(row["amount"]), date=row["since"] or "-")
                for row in data["top_overdue"]
            ]
        warnings = [self.env._("Some dealers have overdue payments.")] if data["overdue"] else []
        return self._answer(None, lines, warnings)

    def _intent_repairs(self):
        company = self.env.company
        today, month_start = self._today()
        data = self._dashboard()._maintenance_block(company, month_start)
        lines = [self.env._("Open repairs: %(count)s", count=data["open_repairs"])]
        if data["open_repairs"]:
            # Same "open" rule as the dashboard's maintenance block.
            requests = self.env["maintenance.request"].search(
                [("company_id", "=", company.id), ("stage_id.done", "=", False), ("archive", "=", False)],
                order="request_date, id",
                limit=MAX_NAMES,
            )
            lines += [
                "• %s%s (%s)" % (
                    req.name,
                    " - %s" % req.equipment_id.name if req.equipment_id else "",
                    req.stage_id.name or "-",
                )
                for req in requests
            ]
        lines.append(self.env._("Repair cost this month: %(amount)s", amount=self._fmt_amount(data["repair_cost_month"])))
        lines.append(self.env._("Downtime this month: %(hours)s hours", hours=formatLang(self.env, data["downtime_month"], digits=1)))
        return self._answer(None, lines)

    def _intent_kanta(self):
        today, _month_start = self._today()
        data = self._dashboard()._kanta_block(self.env.company, today)
        return self._answer(None, [
            self.env._("Trucks weighed today: %(count)s", count=data["kanta_trucks_today"]),
            self.env._("Wheat received today: %(qty)s", qty=self._fmt_qty(data["kanta_wheat_today_kg"])),
        ])

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------
    @staticmethod
    def _answer(title, lines, warnings=None):
        answer = {"lines": list(lines), "warnings": list(warnings or [])}
        if title:
            answer["title"] = title
        return answer

    def _fmt_qty(self, kg):
        """'12,000 kg (300 maund)': mills think in maunds, stock is kept in kg."""
        return "%s kg (%s maund)" % (
            formatLang(self.env, kg, digits=0),
            formatLang(self.env, kg / KG_PER_MAUND, digits=1),
        )

    def _fmt_amount(self, amount):
        return format_amount(self.env, amount, self.env.company.currency_id)

    @api.model
    def _render_html(self, answers):
        """Answers as chat HTML. Markup escapes every value, so product or
        dealer names can never inject HTML into the chat."""
        blocks = []
        for answer in answers:
            block = Markup("<b>%s</b>") % answer.get("title", "")
            for line in answer["lines"]:
                block += Markup("<br/>%s") % line
            for warning in answer["warnings"]:
                block += Markup("<br/>⚠️ <b>%s</b>") % warning
            blocks.append(block)
        return Markup("<br/><br/>").join(blocks)

    @api.model
    def _render_text(self, answers):
        blocks = []
        for answer in answers:
            rows = [answer.get("title", "")] + answer["lines"] + ["⚠️ %s" % w for w in answer["warnings"]]
            blocks.append("\n".join(rows))
        return "\n\n".join(blocks)

    # ------------------------------------------------------------------
    # Owner chat
    # ------------------------------------------------------------------
    @api.model
    def _get_owner_chat(self, owner):
        """The private chat between the bot and ``owner`` (created if needed)."""
        bot = self._get_bot_user()
        # Created as the bot so the bot is the chat's second member.
        return self.env["discuss.channel"].with_user(bot).sudo()._get_or_create_chat([owner.partner_id.id])

    @api.model
    def _send_welcome(self, owner):
        """Open the owner's chat with the bot and greet them once."""
        bot = self._get_bot_user()
        if not bot or not owner or owner == bot or owner.share:
            return
        channel = self._get_owner_chat(owner)
        already_greeted = self.env["mail.message"].sudo().search_count([
            ("model", "=", "discuss.channel"),
            ("res_id", "=", channel.id),
            ("author_id", "=", bot.partner_id.id),
        ], limit=1)
        if already_greeted:
            return
        body = Markup("%s<br/>%s<br/>%s") % (
            self.env._("Assalam-o-Alaikum %(name)s!", name=owner.name),
            self.env._("I am the Flour Mill Chat Room. Send me a word like \"wheat\", \"atta\", \"bardana\" or \"attendance\" and I will reply with live figures."),
            self.env._("Send \"help\" to see everything I understand."),
        )
        channel.sudo().message_post(
            author_id=bot.partner_id.id,
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

    @api.model
    def _install_setup(self):
        """Called once on install: switch the bot on, make the administrator
        the owner when they are a Flour Mill admin, and greet them."""
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param(PARAM_ENABLED, default=None) is None:
            params.set_param(PARAM_ENABLED, "True")
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        if not params.get_param(PARAM_OWNER) and admin and admin.has_group(ADMIN_GROUP_XMLID):
            params.set_param(PARAM_OWNER, str(admin.id))
        if self._is_enabled() and self._get_owner():
            self._send_welcome(self._get_owner())
