"""
Cold email via SMTP / SendGrid.
Inclui warm-up gradual e verificação de e-mails via Hunter.io / Apollo.io.
"""
import asyncio
import random
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import aiosmtplib
import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    APOLLO_API_KEY,
    EMAIL_DAILY_LIMIT,
    FROM_EMAIL,
    FROM_NAME,
    HUNTER_API_KEY,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
    AGENT_NAME,
    CONSULTANT_NAME,
)

# Assuntos variados para evitar padrão de spam
EMAIL_SUBJECTS = [
    "Uma análise financeira gratuita para você",
    "Oi {name}, vale uma conversa rápida?",
    "30 minutos que podem mudar sua relação com o dinheiro",
    "Análise financeira gratuita — sem compromisso",
    "{name}, uma oportunidade de diagnóstico gratuito",
]


def _pick_subject(name: str) -> str:
    template = random.choice(EMAIL_SUBJECTS)
    return template.format(name=name.split()[0] if name else "")


def _build_plain_text(name: str, body: str) -> str:
    return body


def _build_html(name: str, body: str) -> str:
    body_html = body.replace("\n\n", "</p><p>").replace("\n", "<br>")
    return f"""
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="font-family: Arial, sans-serif; color: #333; max-width: 600px; margin: 0 auto; padding: 20px;">
  <p>{body_html}</p>
  <hr style="border: none; border-top: 1px solid #eee; margin: 24px 0;">
  <p style="font-size: 12px; color: #888;">
    Você recebeu este e-mail porque seu perfil corresponde ao nosso público.
    Para não receber mais mensagens, responda com "descadastrar".
  </p>
</body>
</html>
"""


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=3, max=10))
async def send_email(
    to_email: str,
    to_name: str,
    body: str,
    subject: Optional[str] = None,
) -> bool:
    if not FROM_EMAIL or not SMTP_USER:
        logger.error("Credenciais de e-mail não configuradas")
        return False

    msg = MIMEMultipart("alternative")
    msg["From"] = f"{FROM_NAME} <{FROM_EMAIL}>"
    msg["To"] = f"{to_name} <{to_email}>"
    msg["Subject"] = subject or _pick_subject(to_name)
    msg["Reply-To"] = FROM_EMAIL

    plain = _build_plain_text(to_name, body)
    html = _build_html(to_name, body)
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    try:
        async with aiosmtplib.SMTP(hostname=SMTP_HOST, port=SMTP_PORT) as smtp:
            await smtp.ehlo()
            await smtp.starttls()
            await smtp.login(SMTP_USER, SMTP_PASSWORD)
            await smtp.send_message(msg)

        # Delay entre envios para evitar bloqueio
        await asyncio.sleep(random.uniform(5, 15))
        logger.info(f"E-mail enviado para {to_email}")
        return True

    except Exception as e:
        logger.error(f"Erro ao enviar e-mail para {to_email}: {e}")
        return False


# ── Enriquecimento de leads ───────────────────────────────────────────────────

async def find_email_hunter(
    first_name: str,
    last_name: str,
    domain: str,
) -> Optional[str]:
    if not HUNTER_API_KEY:
        return None
    try:
        url = "https://api.hunter.io/v2/email-finder"
        params = {
            "domain": domain,
            "first_name": first_name,
            "last_name": last_name,
            "api_key": HUNTER_API_KEY,
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
            email = data.get("data", {}).get("email")
            score = data.get("data", {}).get("score", 0)
            if email and score >= 70:
                return email
    except Exception as e:
        logger.debug(f"Hunter.io erro: {e}")
    return None


async def find_email_apollo(
    first_name: str,
    last_name: str,
    company: str,
) -> Optional[str]:
    if not APOLLO_API_KEY:
        return None
    try:
        url = "https://api.apollo.io/v1/people/match"
        payload = {
            "api_key": APOLLO_API_KEY,
            "first_name": first_name,
            "last_name": last_name,
            "organization_name": company,
            "reveal_personal_emails": True,
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload)
            data = resp.json()
            person = data.get("person", {})
            return person.get("email") or None
    except Exception as e:
        logger.debug(f"Apollo.io erro: {e}")
    return None


async def verify_email_hunter(email: str) -> bool:
    if not HUNTER_API_KEY:
        return True  # sem verificação, assume válido
    try:
        url = "https://api.hunter.io/v2/email-verifier"
        params = {"email": email, "api_key": HUNTER_API_KEY}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
            result = data.get("data", {}).get("result", "")
            return result in ("deliverable", "risky")
    except Exception:
        return True


async def find_email_for_lead(name: str, company: str, domain: str = "") -> Optional[str]:
    parts = name.strip().split()
    first = parts[0] if parts else ""
    last = parts[-1] if len(parts) > 1 else ""

    # Tentar Hunter primeiro
    email = await find_email_hunter(first, last, domain or company)
    if email:
        return email

    # Fallback para Apollo
    email = await find_email_apollo(first, last, company)
    if email and await verify_email_hunter(email):
        return email

    return None


# ── Envio de campanha em lote ─────────────────────────────────────────────────

async def send_cold_email_batch(leads: list[dict], body_template: str) -> dict:
    """
    Envia cold email em lote com rate limiting.
    leads: lista de dicts com {name, email}
    """
    sent = 0
    failed = 0

    for i, lead in enumerate(leads):
        if sent >= EMAIL_DAILY_LIMIT:
            logger.warning(f"Limite diário de e-mail atingido ({EMAIL_DAILY_LIMIT})")
            break

        email = lead.get("email", "")
        name = lead.get("name", "")

        if not email:
            email = await find_email_for_lead(name, lead.get("company", ""))
            if not email:
                failed += 1
                continue

        body = body_template.format(
            name=name.split()[0] if name else "",
            full_name=name,
            agent_name=AGENT_NAME,
            consultant=CONSULTANT_NAME,
        )

        success = await send_email(to_email=email, to_name=name, body=body)
        if success:
            sent += 1
        else:
            failed += 1

        # Rate limiting entre envios
        if (i + 1) % 10 == 0:
            await asyncio.sleep(random.uniform(30, 60))

    logger.info(f"Campanha e-mail: {sent} enviados, {failed} falhas")
    return {"sent": sent, "failed": failed}
