import asyncio, json, os
from pathlib import Path
from dotenv import load_dotenv

# garante root no sys.path
ROOT = Path(__file__).resolve().parent
if (ROOT / "ai_core").exists():
    import sys
    sys.path.insert(0, str(ROOT))

from ai_core.market import fetch_candles
from ai_core.strategies import get as get_strategy
from interfaces.telegram_broadcast import send_broadcast_async

load_dotenv("config/.env")

def parse_interval_to_seconds(iv: str) -> int:
    iv = (iv or "").lower().strip()
    if iv.endswith("m"):
        return int(iv[:-1]) * 60
    if iv.endswith("h"):
        return int(iv[:-1]) * 3600
    if iv.endswith("s"):
        return int(iv[:-1])
    # default: minutos
    try:
        return int(iv) * 60
    except:
        return 60

def format_signal_msg(symbol, iv, sig, price):
    return (
        "🤖 KANDAZOR AI X — SINAL\n"
        f"Ativo: {symbol}\n"
        f"Intervalo: {iv}\n"
        f"Ação: {sig['side'].upper()}\n"
        f"Confiança: {sig['confidence']:.2f}\n"
        f"Preço atual: {price:.2f}\n"
        f"Razões: {', '.join(sig['reason'])}"
    )

async def job_runner(job: dict, default_chat_id: int | None):
    symbol   = job["symbol"]
    intrv    = job["interval"]
    strat    = job["strategy"]
    params   = job.get("params", {}) or {}
    chat_id  = job.get("chat_id", default_chat_id)

    tf_sec = parse_interval_to_seconds(intrv)
    generate = get_strategy(strat)

    print(f"[JOB] {symbol} {intrv} via {strat} -> chat {chat_id}")

    while True:
        try:
            candles = fetch_candles(symbol, intrv, limit=200)
            closes  = [c["close"] for c in candles]
            last_px = closes[-1]

            sig = generate(closes, **params)
            if sig["side"] != "hold":
                msg = format_signal_msg(symbol, intrv, sig, last_px)
                await send_broadcast_async(msg, chat_id)
                print(f"[SINAL] {symbol} {intrv} {sig['side']} conf={sig['confidence']:.2f}")
            else:
                print(f"[HOLD] {symbol} {intrv}")

        except Exception as e:
            print(f"[ERRO] {symbol} {intrv} -> {e}")

        await asyncio.sleep(tf_sec)

async def main():
    # carrega jobs
    with open("config/jobs.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)
    jobs = cfg.get("jobs", [])

    # ADMIN_CHAT_ID como fallback
    admin_raw = (os.getenv("ADMIN_CHAT_ID") or "").strip()
    admin_id = int(admin_raw) if admin_raw.isdigit() else None

    if not jobs:
        print("Nenhum job em config/jobs.json")
        return

    # roda tudo em paralelo
    tasks = [asyncio.create_task(job_runner(job, admin_id)) for job in jobs]
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())