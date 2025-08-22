import requests

BINANCE_URL = "https://api.binance.com/api/v3/klines"

def fetch_candles(symbol: str, interval: str = "1m", limit: int = 100):
    params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
    r = requests.get(BINANCE_URL, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    candles = [{"open_time": c[0], "open": float(c[1]), "high": float(c[2]),
                "low": float(c[3]), "close": float(c[4]), "volume": float(c[5]),
                "close_time": c[6]} for c in data]
    return candles
