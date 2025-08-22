import os, time
from dotenv import load_dotenv
from ai_core.market import fetch_candles
from ai_core.signal_ma import ma_crossover_signal
from interfaces.telegram_broadcast import send_broadcast

load_dotenv("config/.env")
SYMBOL = os.getenv("SYMBOL", "BTCUSDT")
INTERVAL = os.getenv("INTERVAL", "1m")

def format_signal_msg(symbol, sig, last_price):
    return (
        "🤖 KANDAZOR AI X — SINAL\n"
        f"Ativo: {symbol}\n"
        f"Ação: {sig['side'].upper()}\n"
        f"Confiança: {sig['confidence']:.2f}\n"
        f"Preço atual: {last_price:.2f}\n"
        f"Razões: {', '.join(sig['reason'])}"
    )

def run_loop():
    print("KANDAZOR AI X — loop iniciado.")
    while True:
        try:
            candles = fetch_candles(SYMBOL, INTERVAL, limit=120)
            closes = [c["close"] for c in candles]
            last_price = closes[-1]
            sig = ma_crossover_signal(closes, fast=9, slow=21)
            if sig["side"] != "hold":
                msg = format_signal_msg(SYMBOL, sig, last_price)
                send_broadcast(msg)
                print("Sinal enviado:", msg.replace("\n", " | "))
            else:
                print("Sem sinal (hold).")
        except Exception as e:
            print("Erro no loop:", e)

        time.sleep(60)

if __name__ == "__main__":
    run_loop()
