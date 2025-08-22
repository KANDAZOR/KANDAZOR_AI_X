from dotenv import load_dotenv
import os
load_dotenv("config/.env")
print("TOKEN repr:", repr(os.getenv("TELEGRAM_BOT_TOKEN")))
print("ADMIN repr:", repr(os.getenv("ADMIN_CHAT_ID")))
