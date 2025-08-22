from __future__ import annotations

import asyncio
from typing import Dict, Any
from telegram import Bot
from telegram.error import Forbidden, BadRequest
from interfaces.subscribers import list_subs, remove_sub


async def broadcast_to_all_subscribers_async(
    bot: Bot,
    text: str,
    *,
    remove_blocked: bool = True,
    per_message_delay_sec: float = 0.05,
) -> Dict[str, Any]:
    """
    Envia 'text' para todos os assinantes.
    Remove 403/blocked automaticamente (se remove_blocked=True).
    Retorna um resumo com contadores.
    """
    subs = list_subs()
    sent = 0
    failed = 0
    removed = 0

    for cid in subs:
        try:
            await bot.send_message(cid, text)
            sent += 1
        except Forbidden:
            failed += 1
            if remove_blocked:
                if remove_sub(cid):
                    removed += 1
        except BadRequest:
            failed += 1
        except Exception:
            failed += 1

        if per_message_delay_sec:
            await asyncio.sleep(per_message_delay_sec)

    return {"total": len(subs), "sent": sent, "failed": failed, "removed": removed}
