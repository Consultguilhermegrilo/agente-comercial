import os
from dotenv import load_dotenv

load_dotenv()

# ── IA ──────────────────────────────────────────────────────────────────────
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")

# ── WhatsApp (Evolution API) ─────────────────────────────────────────────────
EVOLUTION_API_URL: str = os.getenv("EVOLUTION_API_URL", "http://localhost:8080")
EVOLUTION_API_KEY: str = os.getenv("EVOLUTION_API_KEY", "")
WHATSAPP_INSTANCE: str = os.getenv("WHATSAPP_INSTANCE", "agente-w1")

# ── Instagram (Playwright) ───────────────────────────────────────────────────
INSTAGRAM_USER: str = os.getenv("INSTAGRAM_USER", "")
INSTAGRAM_PASS: str = os.getenv("INSTAGRAM_PASS", "")
INSTAGRAM_SESSION_FILE: str = os.getenv("INSTAGRAM_SESSION_FILE", "instagram_session.json")
INSTAGRAM_SESSION_BASE64: str = os.getenv("INSTAGRAM_SESSION_BASE64", "")

# ── LinkedIn (Playwright) ────────────────────────────────────────────────────
LINKEDIN_EMAIL: str = os.getenv("LINKEDIN_EMAIL", "")
LINKEDIN_PASSWORD: str = os.getenv("LINKEDIN_PASSWORD", "")
LINKEDIN_SESSION_FILE: str = os.getenv("LINKEDIN_SESSION_FILE", "linkedin_session.json")
LINKEDIN_SESSION_BASE64: str = os.getenv("LINKEDIN_SESSION_BASE64", "")

# ── Email ────────────────────────────────────────────────────────────────────
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER: str = os.getenv("SMTP_USER", "")
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
FROM_EMAIL: str = os.getenv("FROM_EMAIL", "")
FROM_NAME: str = os.getenv("FROM_NAME", "Mariana | Assistente do Guilherme Grilo")

# ── Enriquecimento de leads ──────────────────────────────────────────────────
APOLLO_API_KEY: str = os.getenv("APOLLO_API_KEY", "")
HUNTER_API_KEY: str = os.getenv("HUNTER_API_KEY", "")

# ── Google Calendar ──────────────────────────────────────────────────────────
GOOGLE_CREDENTIALS_FILE: str = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_TOKEN_FILE: str = os.getenv("GOOGLE_TOKEN_FILE", "token.json")
GOOGLE_TOKEN_BASE64: str = os.getenv("GOOGLE_TOKEN_BASE64", "")
CALENDAR_ID: str = os.getenv("CALENDAR_ID", "primary")
SCHEDULE_START_HOUR: int = int(os.getenv("SCHEDULE_START_HOUR", "9"))
SCHEDULE_END_HOUR: int = int(os.getenv("SCHEDULE_END_HOUR", "18"))
SCHEDULE_DAYS: list[str] = os.getenv("SCHEDULE_DAYS", "MON,TUE,WED,THU,FRI").split(",")
MEETING_DURATION_MINUTES: int = int(os.getenv("MEETING_DURATION_MINUTES", "30"))
SLOTS_TO_OFFER: int = int(os.getenv("SLOTS_TO_OFFER", "3"))

# ── CRM W1nner ───────────────────────────────────────────────────────────────
W1NNER_URL: str = os.getenv("W1NNER_URL", "https://app.w1consultoria.com.br")
W1NNER_EMAIL: str = os.getenv("W1NNER_EMAIL", "")
W1NNER_PASSWORD: str = os.getenv("W1NNER_PASSWORD", "")
W1NNER_SESSION_FILE: str = os.getenv("W1NNER_SESSION_FILE", "w1nner_session.json")
W1NNER_SESSION_BASE64: str = os.getenv("W1NNER_SESSION_BASE64", "")

# ── Notificações ─────────────────────────────────────────────────────────────
GUILHERME_WHATSAPP: str = os.getenv("GUILHERME_WHATSAPP", "")

# ── Consultor / Persona ──────────────────────────────────────────────────────
CONSULTANT_NAME: str = os.getenv("CONSULTANT_NAME", "Guilherme Grilo")
CONSULTANT_TITLE: str = os.getenv("CONSULTANT_TITLE", "Partner e Consultor Financeiro")
COMPANY_NAME: str = os.getenv("COMPANY_NAME", "W1 Consultoria")
AGENT_NAME: str = os.getenv("AGENT_NAME", "Mariana")

# ── Limites de segurança por canal ───────────────────────────────────────────
INSTAGRAM_DAILY_DM_LIMIT: int = int(os.getenv("INSTAGRAM_DAILY_DM_LIMIT", "25"))
LINKEDIN_DAILY_CONNECTION_LIMIT: int = int(os.getenv("LINKEDIN_DAILY_CONNECTION_LIMIT", "20"))
WHATSAPP_DAILY_MESSAGE_LIMIT: int = int(os.getenv("WHATSAPP_DAILY_MESSAGE_LIMIT", "80"))
EMAIL_DAILY_LIMIT: int = int(os.getenv("EMAIL_DAILY_LIMIT", "150"))

# ── Cadência de follow-up (dias) ─────────────────────────────────────────────
FOLLOWUP_DAYS: list[int] = [int(d) for d in os.getenv("FOLLOWUP_DAYS", "3,7,14").split(",")]

# ── Banco de dados ───────────────────────────────────────────────────────────
DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./agente.db")

# ── Railway / Deploy ─────────────────────────────────────────────────────────
PORT: int = int(os.getenv("PORT", "8000"))
ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

# ── Controle do agente ───────────────────────────────────────────────────────
AGENT_PAUSED: bool = os.getenv("AGENT_PAUSED", "false").lower() == "true"

# ── Delays humanos (segundos) ────────────────────────────────────────────────
HUMAN_DELAY_MIN: int = int(os.getenv("HUMAN_DELAY_MIN", "30"))
HUMAN_DELAY_MAX: int = int(os.getenv("HUMAN_DELAY_MAX", "90"))
PLAYWRIGHT_ACTION_DELAY_MIN: int = int(os.getenv("PLAYWRIGHT_ACTION_DELAY_MIN", "1000"))
PLAYWRIGHT_ACTION_DELAY_MAX: int = int(os.getenv("PLAYWRIGHT_ACTION_DELAY_MAX", "3000"))
