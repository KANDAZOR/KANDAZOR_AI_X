# interfaces/telegram_bot_admin.py
from __future__ import annotations

"""
KANDAZOR AI X — Telegram Admin Bot
----------------------------------
- Públicos: /start /help /status /id /ping /reset /subscribe /unsubscribe
- Admin:   /addsub /remsub /listsub /broadcast /config
- Health:  /health (/diag, /selftest)
- Chat GPT: qualquer texto sem "/" vira conversa com memória curta
"""

import logging
import asyncio
import shutil
import sys
from datetime import datetime, timezone
from importlib import metadata as importlib_metadata
from typing import Dict, Iterable, List

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from ai_core.settings import get_settings
from ai_core.llm_client import LLMClient  # ajuste se o arquivo for ai_core/llm.py
from interfaces.subscribers import add_sub, remove_sub, list_subs, is_subscribed
from interfaces.telegram_broadcast import broadcast_to_all_subscribers_async

# ----------------- Logging -----------------
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("kandazor.admin")

# ----------------- Config ------------------
settings = get_settings()
ADMIN_CHAT_ID = settings.admin_chat_id

BOT_VERSION = "0.3.0"
STARTED_AT = datetime.now(timezone.utc)

# LLM + memória por chat (em memória)
llm = LLMClient(settings)
_chat_memory: Dict[int, List[Dict[str, str]]] = {}  # chat_id -> [{"role": "...", "content": "..."}]
_MEMORY_LIMIT = max(1, getattr(settings, "chat_memory_messages", 10))

# ----------------- Helpers genéricos -----------------
def _is_admin(update: Update) -> bool:
    if ADMIN_CHAT_ID is None:
        return False
    uid = update.effective_user.id if update.effective_user else None
    return uid == ADMIN_CHAT_ID

async def _safe_reply(update: Update, text: str, *, parse_mode: str | None = None):
    msg = update.effective_message
    if msg:
        await msg.reply_text(text, parse_mode=parse_mode)
    else:
        chat = update.effective_chat
        if chat:
            await chat.send_message(text, parse_mode=parse_mode)
        else:
            log.warning("Sem effective_message e sem effective_chat – não respondi.")

def _fmt_list(items: Iterable[int]) -> str:
    return ", ".join(str(x) for x in items)

def _mask_secret(s: str | None, show: int = 4) -> str:
    if not s:
        return "—"
    s = s.strip()
    if len(s) <= show * 2:
        return "*" * len(s)
    return s[:show] + "…" + s[-show:]

def _fmt_uptime() -> str:
    delta = datetime.now(timezone.utc) - STARTED_AT
    secs = int(delta.total_seconds())
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)

def _mem_for(chat_id: int) -> List[Dict[str, str]]:
    mem = _chat_memory.setdefault(chat_id, [])
    if len(mem) > _MEMORY_LIMIT:
        _chat_memory[chat_id] = mem[-_MEMORY_LIMIT:]
    return _chat_memory[chat_id]

# ----------------- HEALTH / DIAG -----------------
def _pkg_ver(name: str) -> str:
    try:
        return importlib_metadata.version(name)
    except importlib_metadata.PackageNotFoundError:
        return "—"

def _ok(b: bool) -> str:
    return "✅" if b else "❌"

async def health_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    results = []  # cada item: dict(name, ok, weight, hint, err, ai)
    core_weight = core_score = 0
    ai_weight = ai_score = 0

    async def add(name, weight, hint, coro=None, *, direct_ok: bool | None = None, ai=False, timeout=10):
        nonlocal core_weight, core_score, ai_weight, ai_score
        ok = False
        err = None
        if direct_ok is not None:
            ok = bool(direct_ok)
        elif coro is not None:
            try:
                ok = await asyncio.wait_for(coro(), timeout=timeout)
            except Exception as e:
                ok, err = False, f"{e.__class__.__name__}: {e}"
        results.append({"name": name, "ok": ok, "weight": weight, "hint": hint, "err": err, "ai": ai})
        if ai:
            ai_weight += weight
            if ok: ai_score += weight
        else:
            core_weight += weight
            if ok: core_score += weight

    # ---- CORE / TELEGRAM ----
    await add(
        "Config: TELEGRAM_BOT_TOKEN presente e válido",
        3,
        "Edite config/.env com TELEGRAM_BOT_TOKEN=... (sem aspas).",
        direct_ok=bool(settings.telegram_bot_token and ":" in settings.telegram_bot_token and len(settings.telegram_bot_token) >= 40),
    )
    await add(
        "Config: ADMIN_CHAT_ID definido",
        1,
        "Defina ADMIN_CHAT_ID=seu_id_numérico no config/.env.",
        direct_ok=ADMIN_CHAT_ID is not None,
    )

    async def _tg_api_ok():
        me = await context.bot.get_me()
        return bool(me and me.id)
    await add("Telegram API acessível (getMe)", 3, "Verifique a rede/firewall ou o token.", _tg_api_ok)

    async def _send_action_ok():
        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        return True
    await add("Bot consegue enviar ação 'digitando…'", 1, "Cheque permissões do chat.", _send_action_ok)

    def _subs_ok_sync():
        try:
            subs = list_subs()
            return isinstance(subs, list)
        except Exception:
            return False
    await add("Base de assinantes acessível (data/subscribers.json)", 2, "Cheque permissões/JSON.", direct_ok=_subs_ok_sync())

    await add(
        "Broadcast disponível",
        1,
        "Verifique interfaces/telegram_broadcast.py.",
        direct_ok=callable(broadcast_to_all_subscribers_async),
    )

    # Rate limiter opcional
    try:
        from telegram.ext import AIORateLimiter as _AL  # noqa: F401
        rl_ok = True
    except Exception:
        rl_ok = False
    await add("AIORateLimiter instalado (opcional)", 1, 'Instale: pip install "python-telegram-bot[rate-limiter]"', direct_ok=rl_ok)

    # ffmpeg (útil p/ voz/áudio)
    await add("FFmpeg no PATH (opcional)", 1, "Instale via winget/choco e adicione ao PATH.", direct_ok=shutil.which("ffmpeg") is not None)

    # ---- IA / GPT ----
    await add(
        "LLM habilitado (OPENAI_API_KEY presente)",
        2,
        "Defina OPENAI_API_KEY=... no config/.env e reinicie.",
        direct_ok=bool(getattr(settings, "openai_api_key", None)),
        ai=True,
    )

    async def _llm_roundtrip():
        if not llm.enabled:
            return False
        txt = await llm.chat([], "Responda apenas com: ok")
        return isinstance(txt, str) and len(txt.strip()) > 0
    await add("LLM respondeu a um teste curto", 2, "Verifique OPENAI_API_KEY/modelo/conexão.", _llm_roundtrip, ai=True, timeout=20)

    # ---- Cálculo das porcentagens ----
    core_pct = int(round((core_score / core_weight) * 100)) if core_weight else 0
    ai_pct   = int(round((ai_score   / ai_weight)   * 100)) if ai_weight   else 0
    overall  = int(round(core_pct * 0.7 + ai_pct * 0.3)) if ai_weight else core_pct

    # ---- Versões ----
    py_ver    = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    ptb_ver   = _pkg_ver("python-telegram-bot")
    httpx_ver = _pkg_ver("httpx")
    al_ver    = _pkg_ver("aiolimiter")
    oai_ver   = _pkg_ver("openai")

    # ---- Saída ----
    lines = []
    lines.append("🔎 Healthcheck do KANDAZOR AI X\n")
    lines.append(f"• Núcleo Telegram: {core_pct}%  |  IA (GPT): {ai_pct if ai_weight else '—'}%  |  Geral: {overall}%\n")
    lines.append("📦 Versões:")
    lines.append(f"  - Python: {py_ver}")
    lines.append(f"  - python-telegram-bot: {ptb_ver}")
    lines.append(f"  - httpx: {httpx_ver} | aiolimiter: {al_ver} | openai: {oai_ver}\n")
    lines.append("✅/❌ Itens:")
    for r in results:
        tag = _ok(r["ok"])
        grupo = "AI" if r["ai"] else "Core"
        extra = f"  ({r['err']})" if (r["err"] and not r["ok"]) else ""
        lines.append(f"  - [{grupo}] {tag} {r['name']}{extra}")
    fixes = [f"• {r['name']}: {r['hint']}" for r in results if not r["ok"] and r["hint"]]
    if fixes:
        lines.append("\n🛠 Como corrigir:")
        lines.extend(fixes)
    await _safe_reply(update, "\n".join(lines))

# ----------------- Públicos -----------------
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _safe_reply(update, "🤖 KANDAZOR AI X — Admin online.\n\nUse /help para ver os comandos.")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = [
        "📋 Comandos:",
        "• /start — status do bot",
        "• /help — esta ajuda",
        "• /status — uptime e estatísticas",
        "• /id — mostra o chat_id desta conversa",
        "• /ping — teste rápido",
        "• /reset — limpa o contexto desta conversa",
        "• /subscribe — inscrever este chat para receber sinais",
        "• /unsubscribe — remover este chat da lista",
        "",
        "💬 Conversa natural:",
        "Basta enviar mensagens sem barra (/) que eu respondo como um GPT.",
    ]
    if _is_admin(update):
        lines += [
            "",
            "🔐 Admin:",
            "• /addsub <chat_id>",
            "• /remsub <chat_id>",
            "• /listsub",
            "• /broadcast <texto>",
            "• /config — ver parâmetros do bot",
        ]
    await _safe_reply(update, "\n".join(lines))

async def id_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    uid = update.effective_user.id if update.effective_user else "?"
    cid = chat.id if chat else "?"
    await _safe_reply(update, f"👤 user_id: {uid}\n💬 chat_id: {cid}")

async def ping_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _safe_reply(update, "🏓 pong")

async def reset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    _chat_memory.pop(cid, None)
    await _safe_reply(update, "🧹 Memória deste chat foi limpa.")

# ----------------- Assinaturas -----------------
async def subscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    if is_subscribed(cid):
        await _safe_reply(update, "✅ Este chat já está inscrito.")
        return
    added = add_sub(cid)
    await _safe_reply(update, "🎉 Inscrição concluída!" if added else "ℹ️ Já estava inscrito.")

async def unsubscribe_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    if not is_subscribed(cid):
        await _safe_reply(update, "ℹ️ Este chat não está inscrito.")
        return
    ok = remove_sub(cid)
    await _safe_reply(update, "🧹 Removido." if ok else "⚠️ Não foi possível remover.")

# ----------------- Admin -----------------
async def addsub_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update): return
    if not context.args:
        await _safe_reply(update, "Uso: /addsub <chat_id>"); return
    arg = context.args[0].strip()
    if not arg.isdigit():
        await _safe_reply(update, "Informe um chat_id numérico."); return
    cid = int(arg)
    ok = add_sub(cid)
    await _safe_reply(update, "✅ Adicionado." if ok else "ℹ️ Já estava na lista.")

async def remsub_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update): return
    if not context.args:
        await _safe_reply(update, "Uso: /remsub <chat_id>"); return
    arg = context.args[0].strip()
    if not arg.isdigit():
        await _safe_reply(update, "Informe um chat_id numérico."); return
    cid = int(arg)
    ok = remove_sub(cid)
    await _safe_reply(update, "🧹 Removido." if ok else "ℹ️ Não estava na lista.")

async def listsub_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update): return
    subs = list_subs()
    if not subs:
        await _safe_reply(update, "📭 Sem assinantes."); return
    await _safe_reply(update, f"👥 {len(subs)} assinante(s):\n{_fmt_list(subs)}")

async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update): return
    text = (update.effective_message.text or "").strip()
    parts = text.split(" ", 1)
    if len(parts) < 2 or not parts[1].strip():
        await _safe_reply(update, "Uso: /broadcast <texto>"); return
    msg = parts[1].strip()
    try:
        # compatível com duas assinaturas possíveis
        try:
            summary = await broadcast_to_all_subscribers_async(context.bot, msg)
        except TypeError:
            summary = await broadcast_to_all_subscribers_async(msg)

        if isinstance(summary, dict):
            await _safe_reply(
                update,
                "📣 Broadcast enviado.\n"
                f"• Total: {summary.get('total', '—')}\n"
                f"• Enviadas: {summary.get('sent', '—')}\n"
                f"• Falhas: {summary.get('failed', '—')}\n"
                f"• Removidos: {summary.get('removed', '—')}"
            )
        else:
            await _safe_reply(update, "📣 Broadcast enviado.")
    except Exception as e:
        log.exception("Falha no broadcast: %r", e)
        await _safe_reply(update, "❌ Erro ao enviar broadcast. Veja logs.")

# ----------------- Status / Config -----------------
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    me = await context.bot.get_me()
    subs = list_subs()
    txt = [
        "📊 *Status do Bot*",
        f"• Bot: @{me.username} (id={me.id})",
        f"• Versão: {BOT_VERSION}",
        f"• Uptime: {_fmt_uptime()}",
        f"• Assinantes: {len(subs)}",
        f"• LLM ativo: {'sim' if llm.enabled else 'não'}",
    ]
    await _safe_reply(update, "\n".join(txt), parse_mode="Markdown")

async def config_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update): return
    subs = list_subs()
    txt = [
        "🛠 *Configuração*",
        f"• Modelo IA: {settings.openai_model}",
        f"• OPENAI_API_KEY: {_mask_secret(getattr(settings, 'openai_api_key', None))}",
        f"• ADMIN_CHAT_ID: {settings.admin_chat_id or '—'}",
        f"• TELEGRAM_BOT_TOKEN: {_mask_secret(settings.telegram_bot_token)}",
        f"• Assinantes atuais: {len(subs)}",
        f"• Memória por chat: {_MEMORY_LIMIT}",
    ]
    await _safe_reply(update, "\n".join(txt), parse_mode="Markdown")

# ----------------- Chat “estilo GPT” -----------------
async def chat_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_text = (update.effective_message.text or "").strip()
    if not user_text:
        return
    mem = _mem_for(chat_id)
    reply = await llm.chat(mem, user_text)
    mem.append({"role": "user", "content": user_text})
    mem.append({"role": "assistant", "content": reply})
    _mem_for(chat_id)  # aplica truncamento
    await _safe_reply(update, reply, parse_mode="Markdown")

# ----------------- Lifecycle / Erros -----------------
async def _post_init(app: Application):
    me = await app.bot.get_me()
    log.info("Bot autenticado como @%s (id=%s)", me.username, me.id)
    if ADMIN_CHAT_ID:
        try:
            await app.bot.send_message(ADMIN_CHAT_ID, f"✅ Bot iniciado como @{me.username}.")
        except Exception as e:
            log.warning("Não consegui notificar o ADMIN_CHAT_ID=%s: %r", ADMIN_CHAT_ID, e)
    else:
        log.warning("ADMIN_CHAT_ID não definido — comandos admin não estarão acessíveis.")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Exceção no handler: %s", context.error)

# ----------------- Wiring -----------------
def build_app() -> Application:
    builder = (
        Application
        .builder()
        .token(settings.telegram_bot_token)
        .post_init(_post_init)
    )
    # Rate limiter opcional
    try:
        from telegram.ext import AIORateLimiter  # type: ignore
        builder = builder.rate_limiter(AIORateLimiter())
    except Exception:
        pass

    app = builder.build()

    # Públicos
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("id", id_cmd))
    app.add_handler(CommandHandler("ping", ping_cmd))
    app.add_handler(CommandHandler("reset", reset_cmd))
    app.add_handler(CommandHandler("health", health_cmd))   # novo
    app.add_handler(CommandHandler("diag", health_cmd))     # alias
    app.add_handler(CommandHandler("selftest", health_cmd)) # alias

    # Assinatura
    app.add_handler(CommandHandler("subscribe", subscribe_cmd))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe_cmd))

    # Admin
    app.add_handler(CommandHandler("addsub", addsub_cmd))
    app.add_handler(CommandHandler("remsub", remsub_cmd))
    app.add_handler(CommandHandler("listsub", listsub_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("config", config_cmd))

    # Chat estilo GPT: qualquer texto que não seja comando
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat_message))

    app.add_error_handler(error_handler)
    return app

def main():
    app = build_app()
    print("telegram_bot_admin: iniciando polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
