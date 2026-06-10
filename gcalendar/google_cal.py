"""
Integração Google Calendar — leitura de slots disponíveis e criação de eventos.
Não usa Calendly — integração direta via Google Calendar API.
"""
import asyncio
import base64
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from loguru import logger

from config.settings import (
    CALENDAR_ID,
    CONSULTANT_NAME,
    GOOGLE_CREDENTIALS_FILE,
    GOOGLE_TOKEN_BASE64,
    GOOGLE_TOKEN_FILE,
    MEETING_DURATION_MINUTES,
    SCHEDULE_DAYS,
    SCHEDULE_END_HOUR,
    SCHEDULE_START_HOUR,
    SLOTS_TO_OFFER,
)

SCOPES = ["https://www.googleapis.com/auth/calendar"]

_WEEKDAY_MAP = {
    "MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6
}

PT_WEEKDAYS = {
    0: "Segunda", 1: "Terça", 2: "Quarta",
    3: "Quinta", 4: "Sexta", 5: "Sábado", 6: "Domingo",
}

PT_MONTHS = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril",
    5: "maio", 6: "junho", 7: "julho", 8: "agosto",
    9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}


# ── Auth ──────────────────────────────────────────────────────────────────────

def _restore_token_from_base64() -> None:
    if GOOGLE_TOKEN_BASE64 and not os.path.exists(GOOGLE_TOKEN_FILE):
        try:
            decoded = base64.b64decode(GOOGLE_TOKEN_BASE64).decode()
            with open(GOOGLE_TOKEN_FILE, "w") as f:
                f.write(decoded)
            logger.info("token.json restaurado a partir da variável de ambiente base64")
        except Exception as e:
            logger.error(f"Erro ao restaurar token.json do base64: {e}")


def _get_credentials() -> Optional[Credentials]:
    _restore_token_from_base64()

    creds = None
    if os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                with open(GOOGLE_TOKEN_FILE, "w") as f:
                    f.write(creds.to_json())
                logger.info("Token Google Calendar renovado")
            except RefreshError:
                logger.error("Token Google Calendar expirado — reautorização necessária")
                return None
        else:
            if not os.path.exists(GOOGLE_CREDENTIALS_FILE):
                logger.error(f"credentials.json não encontrado: {GOOGLE_CREDENTIALS_FILE}")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
            with open(GOOGLE_TOKEN_FILE, "w") as f:
                f.write(creds.to_json())
            logger.info("Autorização Google Calendar concluída")

    return creds


def _get_service():
    creds = _get_credentials()
    if not creds:
        raise RuntimeError("Credenciais Google Calendar indisponíveis")
    return build("calendar", "v3", credentials=creds)


# ── Lógica de slots ───────────────────────────────────────────────────────────

def _is_working_day(dt: datetime) -> bool:
    allowed_weekdays = {_WEEKDAY_MAP[d] for d in SCHEDULE_DAYS if d in _WEEKDAY_MAP}
    return dt.weekday() in allowed_weekdays


def _format_slot_label(start: datetime) -> str:
    weekday = PT_WEEKDAYS[start.weekday()]
    day = start.day
    month = PT_MONTHS[start.month]
    hour = start.strftime("%Hh")
    return f"{weekday}, dia {day} de {month}, às {hour}"


def _generate_candidate_slots(days_ahead: int = 7) -> list[datetime]:
    tz = timezone.utc
    now = datetime.now(tz)
    slots = []

    current = now.replace(hour=SCHEDULE_START_HOUR, minute=0, second=0, microsecond=0)
    if current <= now:
        current += timedelta(days=1)

    end_date = now + timedelta(days=days_ahead)

    while current < end_date:
        if _is_working_day(current):
            hour = SCHEDULE_START_HOUR
            while hour + (MEETING_DURATION_MINUTES / 60) <= SCHEDULE_END_HOUR:
                slot_dt = current.replace(hour=hour, minute=0)
                if slot_dt > now + timedelta(hours=2):
                    slots.append(slot_dt)
                hour += 1
        current += timedelta(days=1)

    return slots


def _get_busy_times(service, time_min: datetime, time_max: datetime) -> list[tuple]:
    body = {
        "timeMin": time_min.isoformat(),
        "timeMax": time_max.isoformat(),
        "items": [{"id": CALENDAR_ID}],
    }
    result = service.freebusy().query(body=body).execute()
    busy = result.get("calendars", {}).get(CALENDAR_ID, {}).get("busy", [])
    return [
        (
            datetime.fromisoformat(b["start"].replace("Z", "+00:00")),
            datetime.fromisoformat(b["end"].replace("Z", "+00:00")),
        )
        for b in busy
    ]


def _is_slot_free(slot_start: datetime, busy_times: list[tuple]) -> bool:
    slot_end = slot_start + timedelta(minutes=MEETING_DURATION_MINUTES)
    for busy_start, busy_end in busy_times:
        if slot_start < busy_end and slot_end > busy_start:
            return False
    return True


# ── API pública ───────────────────────────────────────────────────────────────

async def get_available_slots(days_ahead: int = 7) -> list[dict]:
    """Retorna os próximos slots disponíveis no Google Calendar do Guilherme."""

    def _sync_get():
        service = _get_service()
        now = datetime.now(timezone.utc)
        time_max = now + timedelta(days=days_ahead)
        busy_times = _get_busy_times(service, now, time_max)

        candidates = _generate_candidate_slots(days_ahead)
        free_slots = []

        for slot_start in candidates:
            if _is_slot_free(slot_start, busy_times):
                slot_end = slot_start + timedelta(minutes=MEETING_DURATION_MINUTES)
                free_slots.append({
                    "start": slot_start,
                    "end": slot_end,
                    "label": _format_slot_label(slot_start),
                })
            if len(free_slots) >= SLOTS_TO_OFFER:
                break

        return free_slots

    try:
        loop = asyncio.get_event_loop()
        slots = await loop.run_in_executor(None, _sync_get)
        logger.info(f"Google Calendar: {len(slots)} slots disponíveis encontrados")
        return slots
    except Exception as e:
        logger.error(f"Erro ao buscar slots Google Calendar: {e}")
        return []


async def create_calendar_event(lead, start: datetime, end: datetime) -> Optional[str]:
    """Cria evento no Google Calendar e retorna o event_id."""

    def _sync_create():
        service = _get_service()

        description_parts = [
            f"Lead: {lead.name}",
            f"Canal: {lead.channel.value}",
        ]
        if lead.phone:
            description_parts.append(f"Telefone: {lead.phone}")
        if lead.email:
            description_parts.append(f"E-mail: {lead.email}")
        if lead.profession:
            description_parts.append(f"Profissão: {lead.profession}")
        if lead.life_moment:
            description_parts.append(f"Momento de vida: {lead.life_moment}")
        if lead.notes:
            description_parts.append(f"\nContexto da conversa:\n{lead.notes}")

        attendees = []
        if lead.email:
            attendees.append({"email": lead.email})

        event_body = {
            "summary": f"Análise Financeira — {lead.name}",
            "description": "\n".join(description_parts),
            "start": {
                "dateTime": start.isoformat(),
                "timeZone": "America/Sao_Paulo",
            },
            "end": {
                "dateTime": end.isoformat(),
                "timeZone": "America/Sao_Paulo",
            },
            "attendees": attendees,
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "popup", "minutes": 60},
                    {"method": "email", "minutes": 60},
                ],
            },
            "conferenceData": {
                "createRequest": {
                    "requestId": f"meet-{lead.id}-{int(start.timestamp())}",
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }

        result = service.events().insert(
            calendarId=CALENDAR_ID,
            body=event_body,
            conferenceDataVersion=1,
            sendUpdates="all",
        ).execute()

        return result.get("id")

    try:
        loop = asyncio.get_event_loop()
        event_id = await loop.run_in_executor(None, _sync_create)
        logger.info(f"Evento criado no Google Calendar: {event_id} para {lead.name}")
        return event_id
    except Exception as e:
        logger.error(f"Erro ao criar evento Google Calendar: {e}")
        return None


async def cancel_calendar_event(event_id: str) -> bool:
    def _sync_cancel():
        service = _get_service()
        service.events().delete(calendarId=CALENDAR_ID, eventId=event_id).execute()
        return True

    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _sync_cancel)
        logger.info(f"Evento {event_id} cancelado no Google Calendar")
        return True
    except Exception as e:
        logger.error(f"Erro ao cancelar evento {event_id}: {e}")
        return False
