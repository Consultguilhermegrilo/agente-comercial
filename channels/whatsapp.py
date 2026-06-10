"""
Integração WhatsApp via Evolution API (open-source).
Número secundário dedicado para prospecção.
"""
import asyncio
import random
from typing import Any, Optional

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    EVOLUTION_API_KEY,
    EVOLUTION_API_URL,
    WHATSAPP_DAILY_MESSAGE_LIMIT,
    WHATSAPP_INSTANCE,
)


def _headers() -> dict:
    return {"apikey": EVOLUTION_API_KEY, "Content-Type": "application/json"}


def _normalize_phone(phone: str) -> str:
    digits = "".join(filter(str.isdigit, phone))
    if not digits.startswith("55"):
        digits = "55" + digits
    return digits


# ── Health / Conexão ──────────────────────────────────────────────────────────

async def check_connection() -> dict:
    url = f"{EVOLUTION_API_URL}/instance/connectionState/{WHATSAPP_INSTANCE}"
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url, headers=_headers())
        resp.raise_for_status()
        return resp.json()


async def get_qr_code() -> Optional[str]:
    url = f"{EVOLUTION_API_URL}/instance/connect/{WHATSAPP_INSTANCE}"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(url, headers=_headers())
        data = resp.json()
        return data.get("base64") or data.get("qrcode")


async def ensure_connected() -> bool:
    try:
        state = await check_connection()
        status = state.get("instance", {}).get("state", "")
        if status == "open":
            return True
        logger.warning(f"WhatsApp desconectado (estado: {status})")
        return False
    except Exception as e:
        logger.error(f"Erro ao verificar conexão WhatsApp: {e}")
        return False


# ── Envio de mensagens ────────────────────────────────────────────────────────

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=8))
async def send_whatsapp_message(phone: str, message: str) -> bool:
    if not await ensure_connected():
        logger.error("WhatsApp não conectado — mensagem não enviada")
        return False

    phone_normalized = _normalize_phone(phone)
    url = f"{EVOLUTION_API_URL}/message/sendText/{WHATSAPP_INSTANCE}"
    payload = {
        "number": phone_normalized,
        "options": {
            "delay": random.randint(1000, 3000),
            "presence": "composing",
        },
        "textMessage": {"text": message},
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(url, json=payload, headers=_headers())
        if resp.status_code in (200, 201):
            logger.info(f"WhatsApp enviado para {phone_normalized[:8]}***")
            return True
        logger.error(f"Falha WhatsApp {resp.status_code}: {resp.text[:200]}")
        return False


async def send_typing_indicator(phone: str, seconds: int = 3) -> None:
    phone_normalized = _normalize_phone(phone)
    url = f"{EVOLUTION_API_URL}/chat/presence/{WHATSAPP_INSTANCE}"
    payload = {
        "number": phone_normalized,
        "options": {"presence": "composing", "delay": seconds * 1000},
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(url, json=payload, headers=_headers())
    except Exception:
        pass  # não crítico


# ── Recebimento de mensagens (webhook) ────────────────────────────────────────

def parse_incoming_webhook(payload: dict) -> Optional[dict]:
    """
    Extrai dados relevantes do webhook do Evolution API.
    Retorna dict com {phone, name, message, instance} ou None.
    """
    try:
        event = payload.get("event", "")
        if event not in ("messages.upsert", "messages.update"):
            return None

        data = payload.get("data", {})
        if not data:
            return None

        # Ignorar mensagens próprias
        key = data.get("key", {})
        if key.get("fromMe"):
            return None

        message_obj = data.get("message", {})
        text = (
            message_obj.get("conversation")
            or message_obj.get("extendedTextMessage", {}).get("text")
            or ""
        )
        if not text:
            return None

        remote_jid = key.get("remoteJid", "")
        phone = remote_jid.replace("@s.whatsapp.net", "").replace("@g.us", "")

        push_name = data.get("pushName", "") or phone

        return {
            "phone": phone,
            "name": push_name,
            "message": text,
            "instance": payload.get("instance", ""),
            "channel": "whatsapp",
        }

    except Exception as e:
        logger.error(f"Erro ao parsear webhook WhatsApp: {e}")
        return None


# ── Busca de contatos / Leads WhatsApp ───────────────────────────────────────

async def get_whatsapp_contacts() -> list[dict]:
    """Retorna contatos já na agenda (para qualificação de leads inbound)."""
    url = f"{EVOLUTION_API_URL}/chat/findContacts/{WHATSAPP_INSTANCE}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json={}, headers=_headers())
            data = resp.json()
            contacts = data if isinstance(data, list) else data.get("contacts", [])
            return [
                {
                    "phone": c.get("id", "").replace("@s.whatsapp.net", ""),
                    "name": c.get("name") or c.get("pushName") or "",
                }
                for c in contacts
                if c.get("id", "").endswith("@s.whatsapp.net")
            ]
    except Exception as e:
        logger.error(f"Erro ao buscar contatos WhatsApp: {e}")
        return []
