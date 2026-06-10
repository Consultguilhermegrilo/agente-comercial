"""
Banco de dados de leads e conversas.
SQLite em desenvolvimento, PostgreSQL em produção (Railway).
"""
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from loguru import logger
from sqlalchemy import (
    Boolean, Column, DateTime, Enum as SAEnum, Integer,
    String, Text, create_engine, event, text,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config.settings import DATABASE_URL


# ── Estados do funil ──────────────────────────────────────────────────────────

class LeadStatus(str, Enum):
    NOVO = "NOVO"
    ABORDADO = "ABORDADO"
    SEM_RESPOSTA = "SEM_RESPOSTA"
    FOLLOW_UP_1 = "FOLLOW_UP_1"
    FOLLOW_UP_2 = "FOLLOW_UP_2"
    FOLLOW_UP_3 = "FOLLOW_UP_3"
    RESPONDEU_POSITIVO = "RESPONDEU_POSITIVO"
    RESPONDEU_NEGATIVO = "RESPONDEU_NEGATIVO"
    QUALIFICADO = "QUALIFICADO"
    VERIFICANDO_CRM = "VERIFICANDO_CRM"
    CRM_LIVRE = "CRM_LIVRE"
    CRM_BLOQUEADO = "CRM_BLOQUEADO"
    AGUARDANDO_GUILHERME = "AGUARDANDO_GUILHERME"
    BUSCANDO_HORARIO = "BUSCANDO_HORARIO"
    REUNIAO_AGENDADA = "REUNIAO_AGENDADA"
    CONCLUIDO = "CONCLUIDO"
    ARQUIVADO = "ARQUIVADO"
    OPT_OUT = "OPT_OUT"


class Channel(str, Enum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    LINKEDIN = "linkedin"
    EMAIL = "email"


# ── ORM ───────────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    phone = Column(String(30), nullable=True, index=True)
    email = Column(String(200), nullable=True, index=True)
    channel = Column(SAEnum(Channel), nullable=False)
    channel_id = Column(String(300), nullable=True)  # username/url/número
    status = Column(SAEnum(LeadStatus), default=LeadStatus.NOVO, nullable=False, index=True)

    # Dados de perfil coletados no scraping
    profession = Column(String(200), nullable=True)
    company = Column(String(200), nullable=True)
    bio = Column(Text, nullable=True)
    gender = Column(String(20), nullable=True)
    profile_context = Column(Text, nullable=True)  # contexto livre do perfil

    # Qualificação
    score = Column(Integer, default=0)
    is_company = Column(Boolean, default=False)
    life_moment = Column(String(500), nullable=True)  # filho, imóvel, empresa, etc.

    # CRM W1nner
    crm_checked = Column(Boolean, default=False)
    crm_blocked = Column(Boolean, default=False)
    crm_consultant = Column(String(200), nullable=True)
    crm_consultant_phone = Column(String(30), nullable=True)
    crm_leader = Column(String(200), nullable=True)

    # Agendamento
    meeting_datetime = Column(DateTime, nullable=True)
    calendar_event_id = Column(String(200), nullable=True)

    # Controle
    approached_at = Column(DateTime, nullable=True)
    last_message_at = Column(DateTime, nullable=True)
    followup_count = Column(Integer, default=0)
    opt_out = Column(Boolean, default=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    # Origem do lead
    source_hashtag = Column(String(200), nullable=True)
    source_profile = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    lead_id = Column(Integer, nullable=False, index=True)
    channel = Column(SAEnum(Channel), nullable=False)
    direction = Column(String(10), nullable=False)  # "in" | "out"
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AgentState(Base):
    __tablename__ = "agent_state"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))


class DailyCounter(Base):
    __tablename__ = "daily_counters"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), nullable=False)  # YYYY-MM-DD
    channel = Column(SAEnum(Channel), nullable=False)
    count = Column(Integer, default=0)


# ── Engine & Session ──────────────────────────────────────────────────────────

def _build_engine():
    url = DATABASE_URL
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = _build_engine()

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA journal_mode=WAL")
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    logger.info("Banco de dados inicializado")


# ── Helpers de Lead ───────────────────────────────────────────────────────────

def upsert_lead(
    db: Session,
    name: str,
    channel: Channel,
    channel_id: str,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    **kwargs,
) -> tuple[Lead, bool]:
    """Cria ou retorna lead existente. Retorna (lead, criado)."""
    existing = (
        db.query(Lead)
        .filter(Lead.channel == channel, Lead.channel_id == channel_id)
        .first()
    )
    if existing:
        return existing, False

    lead = Lead(
        name=name,
        channel=channel,
        channel_id=channel_id,
        phone=phone,
        email=email,
        **kwargs,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    logger.info(f"Lead criado: {name} ({channel.value})")
    return lead, True


def update_lead_status(db: Session, lead_id: int, status: LeadStatus) -> None:
    db.query(Lead).filter(Lead.id == lead_id).update(
        {"status": status, "updated_at": datetime.now(timezone.utc)}
    )
    db.commit()
    logger.debug(f"Lead {lead_id} → {status.value}")


def save_message(
    db: Session,
    lead_id: int,
    channel: Channel,
    direction: str,
    content: str,
) -> Message:
    msg = Message(lead_id=lead_id, channel=channel, direction=direction, content=content)
    db.add(msg)
    db.query(Lead).filter(Lead.id == lead_id).update(
        {"last_message_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc)}
    )
    db.commit()
    return msg


def get_conversation_history(db: Session, lead_id: int, limit: int = 20) -> list[dict]:
    messages = (
        db.query(Message)
        .filter(Message.lead_id == lead_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {"role": "assistant" if m.direction == "out" else "user", "content": m.content}
        for m in reversed(messages)
    ]


def get_leads_for_followup(db: Session) -> list[Lead]:
    """Retorna leads que precisam de follow-up hoje."""
    from config.settings import FOLLOWUP_DAYS
    from datetime import timedelta

    now = datetime.now(timezone.utc)
    results = []

    status_day_map = {
        LeadStatus.ABORDADO: FOLLOWUP_DAYS[0] if len(FOLLOWUP_DAYS) > 0 else 3,
        LeadStatus.SEM_RESPOSTA: FOLLOWUP_DAYS[1] if len(FOLLOWUP_DAYS) > 1 else 7,
        LeadStatus.FOLLOW_UP_1: FOLLOWUP_DAYS[2] if len(FOLLOWUP_DAYS) > 2 else 14,
    }

    for status, days in status_day_map.items():
        threshold = now - timedelta(days=days)
        leads = (
            db.query(Lead)
            .filter(
                Lead.status == status,
                Lead.opt_out == False,
                Lead.last_message_at <= threshold,
            )
            .all()
        )
        results.extend(leads)

    return results


def increment_daily_counter(db: Session, channel: Channel) -> int:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    counter = (
        db.query(DailyCounter)
        .filter(DailyCounter.date == today, DailyCounter.channel == channel)
        .first()
    )
    if counter:
        counter.count += 1
        db.commit()
        return counter.count
    else:
        counter = DailyCounter(date=today, channel=channel, count=1)
        db.add(counter)
        db.commit()
        return 1


def get_daily_count(db: Session, channel: Channel) -> int:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    counter = (
        db.query(DailyCounter)
        .filter(DailyCounter.date == today, DailyCounter.channel == channel)
        .first()
    )
    return counter.count if counter else 0


def get_agent_state(db: Session, key: str, default=None):
    row = db.query(AgentState).filter(AgentState.key == key).first()
    if row is None:
        return default
    try:
        return json.loads(row.value)
    except (json.JSONDecodeError, TypeError):
        return row.value


def set_agent_state(db: Session, key: str, value) -> None:
    serialized = json.dumps(value) if not isinstance(value, str) else value
    row = db.query(AgentState).filter(AgentState.key == key).first()
    if row:
        row.value = serialized
        row.updated_at = datetime.now(timezone.utc)
    else:
        row = AgentState(key=key, value=serialized)
        db.add(row)
    db.commit()
