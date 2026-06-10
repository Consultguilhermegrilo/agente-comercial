"""
Integração Instagram via Playwright.
Opera na conta profissional do Guilherme.
Simula comportamento humano com delays e movimentos aleatórios.
"""
import asyncio
import base64
import json
import os
import random
from pathlib import Path
from typing import Optional

from loguru import logger
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    INSTAGRAM_PASS,
    INSTAGRAM_SESSION_BASE64,
    INSTAGRAM_SESSION_FILE,
    INSTAGRAM_USER,
    PLAYWRIGHT_ACTION_DELAY_MAX,
    PLAYWRIGHT_ACTION_DELAY_MIN,
)

_INSTAGRAM_BASE = "https://www.instagram.com"
_browser: Optional[Browser] = None
_context: Optional[BrowserContext] = None


# ── Sessão ─────────────────────────────────────────────────────────────────────

def _load_session_from_base64() -> Optional[list]:
    if not INSTAGRAM_SESSION_BASE64:
        return None
    try:
        decoded = base64.b64decode(INSTAGRAM_SESSION_BASE64).decode()
        return json.loads(decoded)
    except Exception as e:
        logger.error(f"Erro ao decodificar sessão Instagram base64: {e}")
        return None


def _get_session_cookies() -> Optional[list]:
    cookies_b64 = _load_session_from_base64()
    if cookies_b64:
        return cookies_b64

    if os.path.exists(INSTAGRAM_SESSION_FILE):
        with open(INSTAGRAM_SESSION_FILE) as f:
            return json.load(f)

    return None


def _save_session_cookies(cookies: list) -> None:
    with open(INSTAGRAM_SESSION_FILE, "w") as f:
        json.dump(cookies, f)
    logger.info(f"Sessão Instagram salva em {INSTAGRAM_SESSION_FILE}")


# ── Helpers humanos ───────────────────────────────────────────────────────────

async def _human_delay(page: Page) -> None:
    ms = random.randint(PLAYWRIGHT_ACTION_DELAY_MIN, PLAYWRIGHT_ACTION_DELAY_MAX)
    await page.wait_for_timeout(ms)


async def _random_scroll(page: Page) -> None:
    scroll_y = random.randint(100, 400)
    await page.mouse.wheel(0, scroll_y)
    await page.wait_for_timeout(random.randint(500, 1500))


async def _move_mouse_randomly(page: Page) -> None:
    x = random.randint(100, 900)
    y = random.randint(100, 600)
    await page.mouse.move(x, y)
    await page.wait_for_timeout(random.randint(200, 800))


async def _type_humanly(element, text: str) -> None:
    for char in text:
        await element.type(char, delay=random.randint(50, 180))
        if random.random() < 0.05:
            await asyncio.sleep(random.uniform(0.3, 0.8))


# ── Browser ───────────────────────────────────────────────────────────────────

async def _get_browser() -> BrowserContext:
    global _browser, _context
    if _context:
        return _context

    playwright = await async_playwright().start()
    _browser = await playwright.chromium.launch(
        headless=False,
        args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
        ],
    )

    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

    cookies = _get_session_cookies()
    if cookies:
        _context = await _browser.new_context(
            user_agent=ua,
            viewport={"width": 1280, "height": 800},
        )
        await _context.add_cookies(cookies)
        logger.info("Sessão Instagram carregada dos cookies")
    else:
        _context = await _browser.new_context(
            user_agent=ua,
            viewport={"width": 1280, "height": 800},
        )
        await _login(_context)

    return _context


async def _login(context: BrowserContext) -> None:
    page = await context.new_page()
    await page.goto(f"{_INSTAGRAM_BASE}/accounts/login/", wait_until="networkidle")
    await _human_delay(page)

    await page.wait_for_selector('input[name="username"]', timeout=60000)
    await page.fill('input[name="username"]', INSTAGRAM_USER)
    await _human_delay(page)
    await page.fill('input[name="password"]', INSTAGRAM_PASS)
    await _human_delay(page)
    await page.click('button[type="submit"]')
    await page.wait_for_load_state("networkidle")
    await _human_delay(page)

    cookies = await context.cookies()
    _save_session_cookies(cookies)
    await page.close()
    logger.info("Login Instagram realizado com sucesso")


# ── DM ────────────────────────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=2, min=5, max=15))
async def send_instagram_dm(username: str, message: str) -> bool:
    context = await _get_browser()
    page = await context.new_page()
    try:
        username_clean = username.lstrip("@")
        await page.goto(f"{_INSTAGRAM_BASE}/direct/new/", wait_until="networkidle")
        await _human_delay(page)

        await _move_mouse_randomly(page)
        await _random_scroll(page)

        # Buscar usuário no campo de pesquisa do DM
        search_input = await page.wait_for_selector(
            'input[placeholder="Pesquise..."], input[placeholder="Search..."]',
            timeout=10000,
        )
        await _type_humanly(search_input, username_clean)
        await page.wait_for_timeout(2000)

        # Clicar no resultado
        result = await page.wait_for_selector(
            f'[data-testid="user-result-container"], div[role="button"]',
            timeout=8000,
        )
        await result.click()
        await _human_delay(page)

        next_btn = await page.wait_for_selector(
            'button:has-text("Avançar"), button:has-text("Next")',
            timeout=5000,
        )
        await next_btn.click()
        await _human_delay(page)

        # Digitar mensagem
        msg_input = await page.wait_for_selector(
            'textarea[placeholder], div[contenteditable="true"]',
            timeout=8000,
        )
        await msg_input.click()
        await _human_delay(page)

        for part in message.split("\n\n"):
            await _type_humanly(msg_input, part)
            if part != message.split("\n\n")[-1]:
                await page.keyboard.press("Shift+Enter")
                await page.keyboard.press("Shift+Enter")
                await page.wait_for_timeout(random.randint(500, 1000))

        await _human_delay(page)

        # Enviar
        await page.keyboard.press("Enter")
        await page.wait_for_timeout(2000)

        logger.info(f"DM Instagram enviado para @{username_clean}")
        return True

    except Exception as e:
        logger.error(f"Erro ao enviar DM Instagram para {username}: {e}")
        return False
    finally:
        await page.close()


# ── Scraping ──────────────────────────────────────────────────────────────────

async def get_hashtag_users(hashtag: str, limit: int = 20) -> list[dict]:
    """Busca usuários em posts recentes de uma hashtag."""
    context = await _get_browser()
    page = await context.new_page()
    users = []

    try:
        await page.goto(
            f"{_INSTAGRAM_BASE}/explore/tags/{hashtag}/",
            wait_until="networkidle",
        )
        await _human_delay(page)
        await _random_scroll(page)

        posts = await page.query_selector_all('article a[href*="/p/"]')
        post_urls = []
        for post in posts[:min(limit * 2, 40)]:
            href = await post.get_attribute("href")
            if href:
                post_urls.append(f"{_INSTAGRAM_BASE}{href}")

        for url in post_urls[:limit]:
            try:
                await page.goto(url, wait_until="networkidle")
                await _human_delay(page)

                user_link = await page.query_selector('header a[href*="/"]')
                if not user_link:
                    continue

                username_href = await user_link.get_attribute("href")
                username = username_href.strip("/").split("/")[-1] if username_href else None
                if not username:
                    continue

                user_info = await _get_user_basic_info(page, username)
                if user_info:
                    users.append(user_info)
                    if len(users) >= limit:
                        break

                delay = random.randint(8, 20)
                await asyncio.sleep(delay)

            except Exception as e:
                logger.debug(f"Erro ao processar post {url}: {e}")
                continue

    except Exception as e:
        logger.error(f"Erro ao scrape hashtag #{hashtag}: {e}")
    finally:
        await page.close()

    logger.info(f"Hashtag #{hashtag}: {len(users)} usuários encontrados")
    return users


async def get_profile_followers(profile: str, limit: int = 30) -> list[dict]:
    """Busca seguidores de um perfil (ex: @w1consultoria)."""
    context = await _get_browser()
    page = await context.new_page()
    users = []

    try:
        profile_clean = profile.lstrip("@")
        await page.goto(f"{_INSTAGRAM_BASE}/{profile_clean}/", wait_until="networkidle")
        await _human_delay(page)

        followers_link = await page.query_selector('a[href*="/followers/"]')
        if followers_link:
            await followers_link.click()
            await page.wait_for_timeout(2000)

            follower_items = await page.query_selector_all(
                'div[role="dialog"] li, div[role="dialog"] div[tabindex]'
            )
            for item in follower_items[:limit]:
                try:
                    link = await item.query_selector("a")
                    if link:
                        href = await link.get_attribute("href")
                        username = href.strip("/") if href else None
                        if username:
                            users.append({"username": username, "source": f"followers_{profile_clean}"})
                except Exception:
                    continue

    except Exception as e:
        logger.error(f"Erro ao buscar seguidores de {profile}: {e}")
    finally:
        await page.close()

    return users


async def _get_user_basic_info(page: Page, username: str) -> Optional[dict]:
    """Coleta bio e dados básicos do perfil de um usuário."""
    try:
        await page.goto(f"{_INSTAGRAM_BASE}/{username}/", wait_until="networkidle")
        await _human_delay(page)

        bio_el = await page.query_selector('div[data-testid="user-bio"], span._aacl._aaco._aacu._aacx._aad7._aade')
        bio = await bio_el.inner_text() if bio_el else ""

        name_el = await page.query_selector('h2, h1, span[class*="x1lliihq"]')
        name = await name_el.inner_text() if name_el else username

        posts_el = await page.query_selector('li:nth-child(1) span[class*="x5n08af"]')
        posts_count_text = await posts_el.inner_text() if posts_el else "0"
        try:
            posts_count = int(posts_count_text.replace(",", "").replace(".", ""))
        except ValueError:
            posts_count = 0

        is_private = await page.query_selector('h2[class*="private"], div:has-text("Esta conta é privada")')

        return {
            "username": username,
            "name": name,
            "bio": bio,
            "posts_count": posts_count,
            "is_private": bool(is_private),
            "channel": "instagram",
            "channel_id": username,
        }

    except Exception as e:
        logger.debug(f"Erro ao coletar perfil @{username}: {e}")
        return None


async def get_user_profile(username: str) -> Optional[dict]:
    context = await _get_browser()
    page = await context.new_page()
    try:
        username_clean = username.lstrip("@")
        info = await _get_user_basic_info(page, username_clean)
        return info
    finally:
        await page.close()
