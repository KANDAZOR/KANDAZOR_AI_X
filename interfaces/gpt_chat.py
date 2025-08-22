# interfaces/gpt_chat.py
from __future__ import annotations
from typing import Dict, List
from telegram import Update
from telegram.ext import CommandHandler, ContextTypes
from telegram.constants import ChatAction
from ai_core.settings import Settings
from ai_core.llm_client import LLMClient

# Histórico simples em memória por chat_id
_HISTORY: Dict[int, List[dict]] = {}
_MAX_TURNS = 10  # guarda últimas 10 mensagens (aprox. 5 pares user/assistant)

def _get_hist(cid: int) -> List[dict]:
    return _HISTORY.setdefault(cid, [])

def _append_hist(cid: int, role: str, content: str) -> None:
    h = _get_hist(cid)
    h.append({"role": role, "content": content})
    # limita tamanho
    if len(h) > _MAX_TURNS:
        del h[: len(h) - _MAX_TURNS]

def register_handlers(app, settings: Settings):
    llm = LLMClient(settings)

    async def ask_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = " ".join(context.args).strip()
        if not query:
            await update.message.reply_text("Uso: /ask <sua pergunta>")
            return

        cid = update.effective_chat.id
        hist = _get_hist(cid)

        await context.bot.send_chat_action(cid, ChatAction.TYPING)
        reply = await llm.chat(hist, query)

        _append_hist(cid, "user", query)
        _append_hist(cid, "assistant", reply)

        # Usa Markdown para leve formatação
        await update.message.reply_text(reply, parse_mode="Markdown")

    async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
        cid = update.effective_chat.id
        _HISTORY.pop(cid, None)
        await update.message.reply_text("🧹 Histórico apagado para este chat.")

    app.add_handler(CommandHandler("ask", ask_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
