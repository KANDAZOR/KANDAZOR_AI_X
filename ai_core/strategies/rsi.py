# ai_core/strategies/rsi.py
def _rsi(closes, period=14):
    """RSI de Wilder (puro Python). Retorna float ou None se dados insuficientes."""
    if not closes or len(closes) < period + 1:
        return None
    gains = []
    losses = []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains.append(diff)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-diff)
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    # suavização de Wilder para o resto da série
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gain = diff if diff > 0 else 0.0
        loss = -diff if diff < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def generate(closes, period=14, low=30, high=70):
    """
    Retorna: {"side": "buy"/"sell"/"hold", "confidence": float, "reason": [str]}
    Sinal:
      - buy  se RSI < low
      - sell se RSI > high
      - hold caso contrário
    """
    r = _rsi(closes, period=period)
    if r is None:
        return {"side": "hold", "confidence": 0.0, "reason": ["warmup"]}

    side = "hold"
    conf = 0.0
    reasons = [f"rsi={r:.2f}", f"bounds={low}/{high}", f"period={period}"]

    if r < low:
        side = "buy"
        conf = min(1.0, (low - r) / 10.0)  # distância ao limiar
        reasons.append("rsi<low")
    elif r > high:
        side = "sell"
        conf = min(1.0, (r - high) / 10.0)
        reasons.append("rsi>high")
    else:
        reasons.append("inside-range")

    return {"side": side, "confidence": conf, "reason": reasons}
