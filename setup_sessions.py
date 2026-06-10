"""
Realiza login interativo no Instagram, LinkedIn e W1nner via Playwright
e salva os cookies de sessão localmente.
Execute ANTES do deploy no Railway.

Uso: python setup_sessions.py [instagram|linkedin|w1nner|all]
"""
import asyncio
import sys

from loguru import logger


async def setup_instagram():
    print("🔐 Configurando sessão Instagram...")
    from channels.instagram import _login, _get_browser
    context = await _get_browser()
    print("✅ Sessão Instagram salva!")


async def setup_linkedin():
    print("🔐 Configurando sessão LinkedIn...")
    from channels.linkedin import _login, _get_browser
    context = await _get_browser()
    print("✅ Sessão LinkedIn salva!")


async def setup_w1nner():
    print("🔐 Configurando sessão W1nner...")
    from crm.w1nner import _login, _get_browser
    context = await _get_browser()
    print("✅ Sessão W1nner salva!")


async def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "all"

    if target in ("instagram", "all"):
        await setup_instagram()

    if target in ("linkedin", "all"):
        await setup_linkedin()

    if target in ("w1nner", "all"):
        await setup_w1nner()

    print()
    print("Sessões salvas! Para o Railway, execute:")
    print("   python encode_sessions.py")


if __name__ == "__main__":
    asyncio.run(main())
