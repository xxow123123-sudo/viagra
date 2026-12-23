1. Install Python 3.11+.
2. Create an application and bot at https://discord.com/developers/applications
3. Invite the bot with bot and applications.commands scopes; grant Manage Channels, Manage Roles, Send Messages, View Channels, Read Message History, Embed Links. Put bot role above Customer.
4. Copy .env.example to .env and fill token and server ID. Never share token.
5. Run: pip install -r requirements.txt
6. Run: python bot.py
7. Use /setup, /section (repeat for each category), /content, /ticket_panel and /customer_panel. Use /sale inside tickets.
Keep store.db backed up and the process running. This starter has not been tested on a live Discord server.
