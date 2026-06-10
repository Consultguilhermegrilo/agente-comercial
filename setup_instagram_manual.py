import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = await context.new_page()
        await page.goto("https://www.instagram.com/accounts/login/")
        
        print("✅ Navegador aberto!")
        print("👉 Faça login no Instagram manualmente.")
        print("⏳ Aguardando você logar... (pressione Enter aqui depois de logar)")
        input()
        
        cookies = await context.cookies()
        with open("sessions/instagram_session.json", "w") as f:
            json.dump(cookies, f)
        print("✅ Sessão Instagram salva!")
        await browser.close()

asyncio.run(main())
