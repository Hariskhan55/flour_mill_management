{
    "name": "Flour Mill - Chat Bot",
    "version": "19.0.1.0.0",
    "category": "Manufacturing/Flour Mill",
    "summary": "Ask the Flour Mill Chat Room in Discuss for live wheat, flour, bardana, attendance, sales, production, dues and repair figures.",
    "description": """
Flour Mill Chat
===============
A chat bot inside Odoo's own Discuss app (browser or phone), so the mill
owner can ask short questions and get live figures back.

- A "Flour Mill Chat Room" user to chat with in a direct message (no new app icon)
- Understands short English and Roman Urdu keywords, for example
  wheat / gandum, flour / atta, bardana / bags, attendance / hazri,
  sales / bikri, production / pisai, dues / udhaar, repairs / marammat,
  kanta, help
- Figures come from the Flour Mill dashboard, so the bot and the dashboard
  always show the same numbers
- Role based: each Flour Mill role only gets its own topics; the owner and
  Flour Mill admins get everything. The bot only answers in a private chat
  with itself, never in group channels
- Settings > General Settings > Flour Mill Chat: switch the bot on or off
  and choose the mill owner (who gets a welcome message from the bot)
- Fully offline and rule based: no AI service or internet call. The reply
  logic is independent of Discuss (see fms.chatbot.get_reply) so a
  WhatsApp / Telegram connector or an AI layer can be added later
""",
    "author": "Harisdev",
    "license": "LGPL-3",
    "depends": ["mail", "fms_dashboard"],
    "data": [
        "data/fms_chatbot_data.xml",
        "views/res_config_settings_views.xml",
    ],
    "installable": True,
    "application": False,
}
