import asyncio
from interfaces.telegram_broadcast import send_broadcast_async
async def main():
    await send_broadcast_async("🔔 Teste assíncrono OK")
asyncio.run(main())
