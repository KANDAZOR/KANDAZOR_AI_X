import asyncio, sys
from pathlib import Path

# Garante que a pasta raiz do projeto está no sys.path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from interfaces.telegram_broadcast import send_broadcast_async

msg = sys.argv[1] if len(sys.argv) > 1 else "Teste do KANDAZOR AI X"
asyncio.run(send_broadcast_async(msg))