"""Testes unitários para o módulo de cadência de campanha."""
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from core.memory import Channel, Lead, LeadStatus


def _make_lead(**kwargs) -> Lead:
    defaults = {
        "id": 1,
        "name": "João Teste",
        "channel": Channel.WHATSAPP,
        "channel_id": "5511999999999",
        "phone": "5511999999999",
        "status": LeadStatus.NOVO,
        "opt_out": False,
        "score": 50,
        "followup_count": 0,
        "last_message_at": datetime.now(timezone.utc) - timedelta(days=10),
        "approached_at": None,
        "profile_context": None,
        "life_moment": None,
        "notes": None,
    }
    defaults.update(kwargs)
    lead = MagicMock(spec=Lead)
    for k, v in defaults.items():
        setattr(lead, k, v)
    return lead


class TestFollowupCadence:
    """Testes da lógica de cadência de follow-up."""

    def test_dias_sem_mensagem(self):
        from scheduler.followup import _days_since_last_message
        lead = _make_lead(
            last_message_at=datetime.now(timezone.utc) - timedelta(days=5)
        )
        days = _days_since_last_message(lead)
        assert days == 5

    def test_sem_mensagem_retorna_999(self):
        from scheduler.followup import _days_since_last_message
        lead = _make_lead(last_message_at=None)
        assert _days_since_last_message(lead) == 999

    def test_followup_1_no_dia_3(self):
        from scheduler.followup import _days_since_last_message
        lead = _make_lead(
            status=LeadStatus.ABORDADO,
            last_message_at=datetime.now(timezone.utc) - timedelta(days=3),
        )
        assert _days_since_last_message(lead) >= 3


class TestChannelLimits:
    def test_instagram_limit(self):
        from scheduler.campaign import _channel_limit
        assert _channel_limit(Channel.INSTAGRAM) == 25

    def test_linkedin_limit(self):
        from scheduler.campaign import _channel_limit
        assert _channel_limit(Channel.LINKEDIN) == 20

    def test_whatsapp_limit(self):
        from scheduler.campaign import _channel_limit
        assert _channel_limit(Channel.WHATSAPP) == 80

    def test_email_limit(self):
        from scheduler.campaign import _channel_limit
        assert _channel_limit(Channel.EMAIL) == 150


class TestPersonaScripts:
    def test_abertura_whatsapp(self):
        from core.persona import get_opening_message
        msg = get_opening_message("whatsapp", "Maria")
        assert "Maria" in msg
        assert len(msg) > 50

    def test_abertura_instagram(self):
        from core.persona import get_opening_message
        msg = get_opening_message("instagram", "Carlos")
        assert "Carlos" in msg

    def test_followup_1(self):
        from core.persona import get_followup_message
        msg = get_followup_message(1, "Pedro")
        assert "Pedro" in msg or "pedro" in msg.lower()

    def test_followup_3_encerramento(self):
        from core.persona import get_followup_message
        msg = get_followup_message(3, "Ana")
        assert "Ana" in msg

    def test_objecao_sem_dinheiro(self):
        from core.persona import get_objection_response
        resp = get_objection_response("sem_dinheiro")
        assert len(resp) > 30
        assert "gratuita" in resp.lower() or "organização" in resp.lower()

    def test_objecao_gerente_banco(self):
        from core.persona import get_objection_response
        resp = get_objection_response("gerente_banco")
        assert "banco" in resp.lower() or "interesse" in resp.lower()

    def test_detect_positive_intent(self):
        from core.persona import detect_positive_intent
        assert detect_positive_intent("quero sim, me interessa muito")
        assert detect_positive_intent("pode agendar")
        assert not detect_positive_intent("não tenho interesse agora")

    def test_detect_opt_out(self):
        from core.persona import detect_opt_out
        assert detect_opt_out("não quero mais receber mensagens")
        assert detect_opt_out("para de me mandar mensagem")
        assert not detect_opt_out("tudo bem, pode continuar")

    def test_detect_objection_sem_dinheiro(self):
        from core.persona import detect_objection
        assert detect_objection("não tenho dinheiro pra investir") == "sem_dinheiro"

    def test_detect_objection_quanto_custa(self):
        from core.persona import detect_objection
        assert detect_objection("quanto custa a consultoria?") == "quanto_custa"

    def test_detect_objection_sem_tempo(self):
        from core.persona import detect_objection
        assert detect_objection("estou muito ocupado agora") == "sem_tempo"

    def test_scheduling_message_format(self):
        from core.persona import get_scheduling_message
        slots = ["Terça, dia 10, às 10h", "Quarta, dia 11, às 14h"]
        msg = get_scheduling_message(slots)
        assert "10h" in msg or "Terça" in msg

    def test_confirmation_message(self):
        from core.persona import get_confirmation_message
        msg = get_confirmation_message("Terça, 10 de junho, às 10h", "WhatsApp")
        assert "10" in msg or "Terça" in msg
        assert "WhatsApp" in msg
