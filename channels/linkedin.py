"""
Integração LinkedIn via Playwright.
Opera na conta profissional do Guilherme.
LinkedIn detecta automação mais facilmente — delays longos obrigatórios.
"""
import asyncio
import base64
import json
import os
import random
from typing import Optional
from urllib.parse import quote

from loguru import logger
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    LINKEDIN_EMAIL,
    LINKEDIN_PASSWORD,
    LINKEDIN_SESSION_BASE64,
    LINKEDIN_SESSION_FILE,
    PLAYWRIGHT_ACTION_DELAY_MAX,
    PLAYWRIGHT_ACTION_DELAY_MIN,
)

_LINKEDIN_BASE = "https://www.linkedin.com"
_browser: Optional[Browser] = None
_context: Optional[BrowserContext] = None

TARGET_TITLES = [
    "Diretor", "Gerente", "Sócio", "CEO", "CFO", "Fundador",
    "médico", "advogado", "engenheiro", "dentista", "contador",
    "empresário", "partner", "head of",
]


# ── Sessão ─────────────────────────────────────────────────────────────────────

def _load_session_from_base64() -> Optional[list]:
    if not LINKEDIN_SESSION_BASE64:
        return None
    try:
        decoded = base64.b64decode(LINKEDIN_SESSION_BASE64).decode()
        return json.loads(decoded)
    except Exception as e:
        logger.error(f"Erro ao decodificar sessão LinkedIn base64: {e}")
        return None


def _get_session_cookies() -> Optional[list]:
    cookies_b64 = _load_session_from_base64()
    if cookies_b64:
        return cookies_b64
    if os.path.exists(LINKEDIN_SESSION_FILE):
        with open(LINKEDIN_SESSION_FILE) as f:
            return json.load(f)
    return None


def _save_session_cookies(cookies: list) -> None:
    with open(LINKEDIN_SESSION_FILE, "w") as f:
        json.dump(cookies, f)
    logger.info(f"Sessão LinkedIn salva em {LINKEDIN_SESSION_FILE}")


# ── Delays humanos ────────────────────────────────────────────────────────────

async def _human_delay(page: Page, min_ms: int = 2000, max_ms: int = 5000) -> None:
    ms = random.randint(min_ms, max_ms)
    await page.wait_for_timeout(ms)


async def _long_delay() -> None:
    # LinkedIn requer delays mais longos
    seconds = random.uniform(5, 15)
    await asyncio.sleep(seconds)


async def _type_humanly(element, text: str) -> None:
    for char in text:
        await element.type(char, delay=random.randint(60, 200))
        if random.random() < 0.04:
            await asyncio.sleep(random.uniform(0.3, 1.0))


async def _scroll_page(page: Page) -> None:
    for _ in range(random.randint(2, 5)):
        scroll_y = random.randint(200, 600)
        await page.mouse.wheel(0, scroll_y)
        await page.wait_for_timeout(random.randint(800, 2000))


# ── Browser ───────────────────────────────────────────────────────────────────

async def _get_browser() -> BrowserContext:
    global _browser, _context
    if _context:
        return _context

    playwright = await async_playwright().start()
    _browser = await playwright.chromium.launch(
        headless=True,
        args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
    )

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    _context = await _browser.new_context(
        user_agent=ua,
        viewport={"width": 1366, "height": 768},
        extra_http_headers={"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"},
    )

    cookies = _get_session_cookies()
    if cookies:
        await _context.add_cookies(cookies)
        logger.info("Sessão LinkedIn carregada dos cookies")
    else:
        await _login(_context)

    return _context


async def _login(context: BrowserContext) -> None:
    page = await context.new_page()
    await page.goto(f"{_LINKEDIN_BASE}/login", wait_until="networkidle")
    await _human_delay(page, 2000, 4000)

    await page.fill("#username", LINKEDIN_EMAIL)
    await _human_delay(page, 500, 1500)
    await page.fill("#password", LINKEDIN_PASSWORD)
    await _human_delay(page, 1000, 2000)
    await page.click('button[type="submit"]')
    await page.wait_for_load_state("networkidle")
    await _human_delay(page, 3000, 6000)

    cookies = await context.cookies()
    _save_session_cookies(cookies)
    await page.close()
    logger.info("Login LinkedIn realizado com sucesso")


# ── Envio de mensagem ─────────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=3, min=10, max=30))
async def send_linkedin_message(profile_url: str, message: str) -> bool:
    context = await _get_browser()
    page = await context.new_page()
    try:
        await page.goto(profile_url, wait_until="networkidle")
        await _human_delay(page, 3000, 6000)
        await _scroll_page(page)

        msg_btn = await page.query_selector(
            'button:has-text("Mensagem"), button:has-text("Message"), '
            'a:has-text("Mensagem"), a:has-text("Message")'
        )
        if not msg_btn:
            logger.warning(f"Botão de mensagem não encontrado em {profile_url}")
            return False

        await msg_btn.click()
        await _human_delay(page, 2000, 4000)

        msg_input = await page.wait_for_selector(
            'div.msg-form__contenteditable, div[contenteditable="true"]',
            timeout=10000,
        )
        await msg_input.click()
        await _human_delay(page, 1000, 2000)
        await _type_humanly(msg_input, message)
        await _human_delay(page, 2000, 4000)

        send_btn = await page.wait_for_selector(
            'button.msg-form__send-button, button[type="submit"]:has-text("Enviar")',
            timeout=5000,
        )
        await send_btn.click()
        await _long_delay()

        logger.info(f"Mensagem LinkedIn enviada para {profile_url}")
        return True

    except Exception as e:
        logger.error(f"Erro ao enviar mensagem LinkedIn para {profile_url}: {e}")
        return False
    finally:
        await page.close()


async def send_connection_request(profile_url: str, note: Optional[str] = None) -> bool:
    context = await _get_browser()
    page = await context.new_page()
    try:
        await page.goto(profile_url, wait_until="networkidle")
        await _human_delay(page, 3000, 6000)

        connect_btn = await page.query_selector(
            'button:has-text("Conectar"), button:has-text("Connect")'
        )
        if not connect_btn:
            logger.warning(f"Botão conectar não encontrado em {profile_url}")
            return False

        await connect_btn.click()
        await _human_delay(page, 2000, 3000)

        if note:
            add_note_btn = await page.query_selector(
                'button:has-text("Adicionar nota"), button:has-text("Add a note")'
            )
            if add_note_btn:
                await add_note_btn.click()
                await _human_delay(page)
                note_input = await page.wait_for_selector('textarea[name="message"]', timeout=5000)
                await _type_humanly(note_input, note[:300])
                await _human_delay(page)

        send_btn = await page.query_selector(
            'button:has-text("Enviar"), button:has-text("Send")'
        )
        if send_btn:
            await send_btn.click()

        await _long_delay()
        logger.info(f"Convite de conexão enviado para {profile_url}")
        return True

    except Exception as e:
        logger.error(f"Erro ao conectar LinkedIn {profile_url}: {e}")
        return False
    finally:
        await page.close()


# ── Scraping ──────────────────────────────────────────────────────────────────

async def search_linkedin_leads(
    keywords: str = "diretor financeiro São Paulo",
    limit: int = 20,
) -> list[dict]:
    context = await _get_browser()
    page = await context.new_page()
    leads = []

    try:
        encoded = quote(keywords)
        url = f"{_LINKEDIN_BASE}/search/results/people/?keywords={encoded}&origin=GLOBAL_SEARCH_HEADER"
        await page.goto(url, wait_until="networkidle")
        await _human_delay(page, 3000, 6000)
        await _scroll_page(page)

        results = await page.query_selector_all('li.reusable-search__result-container')
        for result in results[:limit]:
            try:
                name_el = await result.query_selector('span.actor-name, span[aria-hidden="true"]')
                name = await name_el.inner_text() if name_el else ""

                title_el = await result.query_selector('.entity-result__primary-subtitle, div.t-14.t-black.t-normal')
                title = await title_el.inner_text() if title_el else ""

                company_el = await result.query_selector('.entity-result__secondary-subtitle')
                company = await company_el.inner_text() if company_el else ""

                profile_link = await result.query_selector('a.app-aware-link')
                profile_url = await profile_link.get_attribute("href") if profile_link else ""

                if name and profile_url and any(
                    t.lower() in title.lower() for t in TARGET_TITLES
                ):
                    leads.append({
                        "name": name.strip(),
                        "title": title.strip(),
                        "company": company.strip(),
                        "profile_url": profile_url.split("?")[0],
                        "channel": "linkedin",
                        "channel_id": profile_url.split("?")[0],
                    })

                await _human_delay(page, 500, 1500)

            except Exception as e:
                logger.debug(f"Erro ao processar resultado LinkedIn: {e}")
                continue

        await _long_delay()

    except Exception as e:
        logger.error(f"Erro ao buscar leads no LinkedIn: {e}")
    finally:
        await page.close()

    logger.info(f"LinkedIn: {len(leads)} leads encontrados para '{keywords}'")
    return leads


async def get_profile_details(profile_url: str) -> Optional[dict]:
    context = await _get_browser()
    page = await context.new_page()
    try:
        await page.goto(profile_url, wait_until="networkidle")
        await _human_delay(page, 2000, 4000)

        name_el = await page.query_selector('h1.text-heading-xlarge, h1')
        name = await name_el.inner_text() if name_el else ""

        title_el = await page.query_selector('div.text-body-medium, div[data-field="headline"]')
        title = await title_el.inner_text() if title_el else ""

        about_el = await page.query_selector('div[data-generated-suggestion-target] span')
        about = await about_el.inner_text() if about_el else ""

        return {
            "name": name.strip(),
            "title": title.strip(),
            "about": about.strip(),
            "profile_url": profile_url,
            "channel": "linkedin",
            "channel_id": profile_url,
        }

    except Exception as e:
        logger.error(f"Erro ao coletar perfil LinkedIn {profile_url}: {e}")
        return None
    finally:
        await page.close()
