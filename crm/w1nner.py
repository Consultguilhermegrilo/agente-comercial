"""
Integração CRM W1nner via Playwright.
FLUXO CRÍTICO: verifica se lead já está na base antes de qualquer agendamento.
"""
import asyncio
import base64
import json
import os
import random
from typing import Optional

from loguru import logger
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    W1NNER_EMAIL,
    W1NNER_PASSWORD,
    W1NNER_SESSION_BASE64,
    W1NNER_SESSION_FILE,
    W1NNER_URL,
    PLAYWRIGHT_ACTION_DELAY_MAX,
    PLAYWRIGHT_ACTION_DELAY_MIN,
)

_browser: Optional[Browser] = None
_context: Optional[BrowserContext] = None


# ── Sessão ─────────────────────────────────────────────────────────────────────

def _load_session_from_base64() -> Optional[list]:
    if not W1NNER_SESSION_BASE64:
        return None
    try:
        decoded = base64.b64decode(W1NNER_SESSION_BASE64).decode()
        return json.loads(decoded)
    except Exception as e:
        logger.error(f"Erro ao decodificar sessão W1nner base64: {e}")
        return None


def _get_session_cookies() -> Optional[list]:
    cookies_b64 = _load_session_from_base64()
    if cookies_b64:
        return cookies_b64
    if os.path.exists(W1NNER_SESSION_FILE):
        with open(W1NNER_SESSION_FILE) as f:
            return json.load(f)
    return None


def _save_session_cookies(cookies: list) -> None:
    with open(W1NNER_SESSION_FILE, "w") as f:
        json.dump(cookies, f)
    logger.info(f"Sessão W1nner salva em {W1NNER_SESSION_FILE}")


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _human_delay(page: Page) -> None:
    ms = random.randint(PLAYWRIGHT_ACTION_DELAY_MIN, PLAYWRIGHT_ACTION_DELAY_MAX)
    await page.wait_for_timeout(ms)


async def _type_humanly(element, text: str) -> None:
    for char in text:
        await element.type(char, delay=random.randint(60, 180))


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

    _context = await _browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
        viewport={"width": 1440, "height": 900},
    )

    cookies = _get_session_cookies()
    if cookies:
        await _context.add_cookies(cookies)
        logger.info("Sessão W1nner carregada dos cookies")
    else:
        await _login(_context)

    return _context


async def _login(context: BrowserContext) -> None:
    page = await context.new_page()
    try:
        await page.goto(f"{W1NNER_URL}/login", wait_until="networkidle")
        await _human_delay(page)

        email_input = await page.wait_for_selector('input[type="email"], input[name="email"]', timeout=10000)
        await _type_humanly(email_input, W1NNER_EMAIL)
        await _human_delay(page)

        pass_input = await page.wait_for_selector('input[type="password"], input[name="password"]', timeout=5000)
        await _type_humanly(pass_input, W1NNER_PASSWORD)
        await _human_delay(page)

        await page.click('button[type="submit"], input[type="submit"]')
        await page.wait_for_load_state("networkidle")
        await _human_delay(page)

        cookies = await context.cookies()
        _save_session_cookies(cookies)
        logger.info("Login W1nner realizado com sucesso")
    finally:
        await page.close()


# ── Fluxo principal CRM ──────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=2, min=5, max=20))
async def verify_and_register_lead(lead) -> dict:
    """
    Verifica se o lead está na base do W1nner e tenta cadastrar.

    Retorna:
    - {"success": True} — lead livre, cadastrado com status Qualificação
    - {"success": False, "blocked": True, "consultant": ..., ...} — lead de outro consultor
    - {"success": False, "error": "..."} — erro técnico
    """
    context = await _get_browser()
    page = await context.new_page()

    try:
        # Navegar para área de contatos → Pessoa Física
        await page.goto(f"{W1NNER_URL}/contatos/pessoa-fisica", wait_until="networkidle")
        await _human_delay(page)

        # Clicar em "+ Adicionar"
        add_btn = await page.wait_for_selector(
            'button:has-text("Adicionar"), a:has-text("+ Adicionar"), button:has-text("+ Novo")',
            timeout=10000,
        )
        await add_btn.click()
        await _human_delay(page)

        # Preencher nome
        name_input = await page.wait_for_selector(
            'input[name="nome"], input[placeholder*="nome"], input[id*="nome"]',
            timeout=8000,
        )
        await _type_humanly(name_input, lead.name)
        await _human_delay(page)

        # Preencher celular (obrigatório)
        if lead.phone:
            phone_input = await page.query_selector(
                'input[name="celular"], input[placeholder*="celular"], input[id*="celular"]'
            )
            if phone_input:
                await _type_humanly(phone_input, lead.phone)
                await _human_delay(page)

        # Preencher e-mail (se disponível)
        if lead.email:
            email_input = await page.query_selector(
                'input[name="email"], input[type="email"]'
            )
            if email_input:
                await _type_humanly(email_input, lead.email)
                await _human_delay(page)

        # Preencher profissão (se disponível)
        if lead.profession:
            prof_input = await page.query_selector(
                'input[name="profissao"], input[placeholder*="profissão"]'
            )
            if prof_input:
                await _type_humanly(prof_input, lead.profession)
                await _human_delay(page)

        # Preencher anotações — origem do lead
        notes_input = await page.query_selector(
            'textarea[name="observacoes"], textarea[name="anotacoes"], textarea[placeholder*="notas"]'
        )
        if notes_input:
            origin_note = lead.notes or f"Lead captado via {lead.channel.value}"
            await _type_humanly(notes_input, origin_note)
            await _human_delay(page)

        # Tentar salvar / confirmar
        save_btn = await page.query_selector(
            'button[type="submit"]:has-text("Salvar"), button:has-text("Confirmar"), button:has-text("Cadastrar")'
        )
        if save_btn:
            await save_btn.click()
            await page.wait_for_timeout(3000)

        # ── Checar se apareceu aviso de conflito ─────────────────────────────
        conflict_result = await _check_conflict_modal(page)
        if conflict_result:
            logger.warning(
                f"Lead {lead.name} bloqueado no W1nner — consultor: {conflict_result.get('consultant')}"
            )
            # Cancelar o modal — NÃO confirmar o cadastro
            cancel_btn = await page.query_selector(
                'button:has-text("Cancelar"), button:has-text("Fechar"), button[aria-label="Close"]'
            )
            if cancel_btn:
                await cancel_btn.click()
            return {"success": False, "blocked": True, **conflict_result}

        logger.info(f"Lead {lead.name} cadastrado no W1nner como livre")
        return {"success": True}

    except Exception as e:
        logger.error(f"Erro no W1nner para lead {lead.id}: {e}")
        return {"success": False, "error": str(e)}
    finally:
        await page.close()


async def _check_conflict_modal(page: Page) -> Optional[dict]:
    """
    Verifica se o modal de conflito apareceu.
    Retorna os dados do consultor responsável ou None se não há conflito.
    """
    try:
        # Checar texto do aviso de conflito
        conflict_texts = [
            "já consta em nossa lista",
            "contato já existe",
            "cliente já cadastrado",
            "já está na base",
        ]

        for text in conflict_texts:
            element = await page.query_selector(
                f'text="{text}", *:has-text("{text}")'
            )
            if element:
                break
        else:
            return None  # sem conflito

        # Extrair informações do modal
        modal_text = await page.inner_text(
            'div[role="dialog"], div.modal, div.alert, div.card'
        )

        result = {}

        # Tentar extrair nome do consultor
        lines = modal_text.split("\n")
        for line in lines:
            line = line.strip()
            if not line:
                continue
            if "consultor" in line.lower() and ":" in line:
                result["consultant"] = line.split(":", 1)[-1].strip()
            elif "líder" in line.lower() and ":" in line:
                result["leader"] = line.split(":", 1)[-1].strip()
            elif "contato" in line.lower() and ":" in line:
                result["consultant_phone"] = line.split(":", 1)[-1].strip()
            elif "status" in line.lower() and ":" in line:
                result["crm_status"] = line.split(":", 1)[-1].strip()

        # Fallback: capturar texto inteiro do modal
        if not result.get("consultant"):
            result["raw_modal"] = modal_text[:500]

        return result

    except Exception as e:
        logger.debug(f"Erro ao checar modal de conflito: {e}")
        return None


async def release_blocked_lead(lead_id: int) -> bool:
    """
    Permite ao Guilherme (via dashboard) liberar um lead bloqueado para continuar.
    Apenas atualiza o status no banco — a retomada do contato é responsabilidade do scheduler.
    """
    from core.memory import LeadStatus, SessionLocal, update_lead_status
    db = SessionLocal()
    try:
        update_lead_status(db, lead_id, LeadStatus.CRM_LIVRE)
        logger.info(f"Lead {lead_id} liberado pelo Guilherme via dashboard")
        return True
    finally:
        db.close()
