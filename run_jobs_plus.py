# run_jobs_plus.py
import asyncio, json, os, random, time
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
if (ROOT / "ai_core").exists():
    import sys
    p = str(ROOT)
    if p not in sys.path:
        sys.path.insert(0, p)

from ai_core.market import fetch_candles  # usa o seu já existente
from ai_core.strategies import get as get_strategy
from interfaces.telegram_broadcast import send_broadcast_async  # já testado por você

load_dotenv("config/.env")

STATE_PATH = ROOT / "data" / "state.json"
STATE_PATH.parent.mkdir(parents=True, exist_ok=True)


def parse_interval_to_seconds(iv: str) -> int:
    iv = (iv or "").lower().strip()
    if iv.endswith("m"):
        return int(iv[:-1]) * 60
    if iv.endswith("h"):
        return int(iv[:-1]) * 3600
    if iv.endswith("s"):
        return int(iv[:-1])
    try:
        return int(iv) * 60
    except:
        return 60


def format_signal_msg(job_name, symbol, iv, sig, price):
    arrow = "🚀" if sig["side"] == "buy" else ("📉" if sig["side"] == "sell" else "⏸️")
    return (
        f"<b>🤖 KANDAZOR AI X — {job_name}</b>\n"
        f"{arrow} <b>Ação:</b> {sig['side'].upper()} • <b>Confiança:</b> {sig['confidence']:.2f}\n"
        f"💵 <b>Preço:</b> {price:,.2f} • <b>Par:</b> {symbol} • <b>TF:</b> {iv}\n"
        f"🧠 <b>Motivos:</b> {', '.join(sig['reason'])}"
    )


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(state: dict):
    try:
        STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


async def _retry_async(fn_coro_factory, attempts=3, base=0.6):
    """
    Retry exponencial com jitter para corotinas.
    fn_coro_factory: função sem argumentos que retorna uma corotina quando chamada.
    """
    last_exc = None
    for i in range(attempts):
        try:
            return await fn_coro_factory()
        except Exception as e:
            last_exc = e
            if i == attempts - 1:
                raise
            await asyncio.sleep(base * (2 ** i) + random.uniform(0, base))
    if last_exc:
        raise last_exc


def _retry_sync(fn, attempts=3, base=0.6):
    last_exc = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:
            last_exc = e
            if i == attempts - 1:
                raise
            time.sleep(base * (2 ** i) + random.uniform(0, base))
    if last_exc:
        raise last_exc


async def job_runner(job: dict, default_chat_id: int | None):
    symbol   = job["symbol"]
    intrv    = job["interval"]
    strat    = job["strategy"]
    params   = job.get("params", {}) or {}
    chat_id  = job.get("chat_id", default_chat_id)
    job_name = job.get("name") or f"{symbol} {intrv} — {strat.upper()}"

    # Anti-spam (defaults seguros)
    min_conf      = float(job.get("min_confidence", 0.05))
    cooldown_mult = float(job.get("cooldown_mult", 3.0))

    tf_sec   = parse_interval_to_seconds(intrv)
    generate = get_strategy(strat)

    # estado persistente
    state = load_state()
    key = job_name  # chave humana
    last_side   = state.get(key, {}).get("last_side", "hold")
    last_sent_ts = float(state.get(key, {}).get("last_sent_ts", 0.0))

    print(f"[JOB+] {job_name} -> {symbol} {intrv} via {strat} | chat {chat_id}")

    while True:
        try:
            # fetch com retry
            candles = _retry_sync(lambda: fetch_candles(symbol, intrv, limit=200))
            closes  = [c["close"] for c in candles]
            last_px = closes[-1]

            sig = generate(closes, **params)
            now = time.time()

            side_changed  = sig["side"] != last_side
            cooled_down   = (now - last_sent_ts) >= (cooldown_mult * tf_sec)
            strong_enough = sig["confidence"] >= min_conf

            should_send = (sig["side"] != "hold") and strong_enough and (side_changed or cooled_down)

            if should_send:
                msg = format_signal_msg(job_name, symbol, intrv, sig, last_px)

                # envio com retry + HTML
                await _retry_async(lambda: send_broadcast_async(msg, chat_id, parse_mode="HTML"))

                print(f"[SINAL+] {job_name} {sig['side']} conf={sig['confidence']:.2f}")
                last_side = sig["side"]
                last_sent_ts = now

                # persiste
                state[key] = {"last_side": last_side, "last_sent_ts": last_sent_ts}
                save_state(state)
            else:
                print(f"[HOLD+] {job_name} side={sig['side']} conf={sig['confidence']:.2f}")

        except Exception as e:
            print(f"[ERRO+] {job_name} -> {e}")

        await asyncio.sleep(tf_sec)


async def main():
    # carrega jobs
    with open(ROOT / "config" / "jobs.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)
    jobs = cfg.get("jobs", [])

    # ADMIN_CHAT_ID como fallback
    admin_raw = (os.getenv("ADMIN_CHAT_ID") or "").strip()
    admin_id = int(admin_raw) if admin_raw.isdigit() else None

    if not jobs:
        print("Nenhum job em config/jobs.json")
        return

    tasks = [asyncio.create_task(job_runner(job, admin_id)) for job in jobs]
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
