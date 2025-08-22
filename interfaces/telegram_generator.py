import os, asyncio
from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from tools.generator import generate_module, generate_ultimate_plan

load_dotenv("config/.env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

async def start(update, context):
    await update.message.reply_text("🤖 Kandazor Generator ativo! Use comandos para criar módulos.")

async def handle_message(update, context):
    text = update.message.text.strip().lower()
    if text.startswith("gera plano") or "ultimate plan" in text:
        path = generate_ultimate_plan(force=True)
        await update.message.reply_text(f"📄 Ultimate Plan regenerado: {path}")
    elif text.startswith("cria "):
        try:
            parts = text.replace("cria","").strip().split()
            name = parts[0]
            kind = parts[1] if len(parts) > 1 else "analysis"
            path = generate_module(name=name, kind=kind)
            await update.message.reply_text(f"✅ Módulo {name} criado em {path}")
        except Exception as e:
            await update.message.reply_text(f"⚠️ Erro: {e}")
    else:
        await update.message.reply_text("❓ Comando não reconhecido. Use: `cria <nome> <tipo>` ou `gera plano`.")

def run_bot():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.run_polling()

if __name__ == "__main__":
    run_bot()
