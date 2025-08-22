def ma_crossover_signal(closes, fast=9, slow=21):
    """Sinal simples por crossover de médias móveis.
    Retorna dict com keys: side (buy/sell/hold), confidence (0.0-1.0), reason (lista).
    """
    if not closes or len(closes) < slow:
        return {"side": "hold", "confidence": 0.0, "reason": ["warmup"]}

    def sma(data, n):
        return sum(data[-n:]) / n

    fast_ma = sma(closes, fast)
    slow_ma = sma(closes, slow)

    if fast_ma > slow_ma:
        side = "buy"
        confidence = min(1.0, (fast_ma/slow_ma - 1) * 10)
        reason = ["fast>slow"]
    elif fast_ma < slow_ma:
        side = "sell"
        confidence = min(1.0, (slow_ma/fast_ma - 1) * 10)
        reason = ["fast<slow"]
    else:
        side = "hold"
        confidence = 0.0
        reason = ["no_cross"]

    return {"side": side, "confidence": confidence, "reason": reason}
