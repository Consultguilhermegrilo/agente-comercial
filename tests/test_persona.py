"""Testes unitários para a persona e geração de resposta."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from core.persona import (
    W1_KNOWLEDGE,
    OBJECTION_RESPONSES,
    OPENING_TEMPLATES,
    FOLLOWUP_TEMPLATES,
    build_system_prompt,
    detect_objection,
    detect_opt_out,
    detect_positive_intent,
    get_objection_response,
    get_opening_message,
)


class TestSystemPrompt:
    def test_contem_nome_agente(self):
        from config.settings import AGENT_NAME
        prompt = build_system_prompt("whatsapp")
        assert AGENT_NAME in prompt

    def test_contem_regras_absolutas(self):
        prompt = build_system_prompt("instagram")
        assert "NUNCA" in prompt or "nunca" in prompt

    def test_contem_canal(self):
        prompt = build_system_prompt("linkedin")
        assert "linkedin" in prompt.lower()

    def test_contem_conhecimento_w1(self):
        assert "100 mil clientes" in W1_KNOWLEDGE
        assert "XP Investimentos" in W1_KNOWLEDGE
        assert "S1NC" in W1_KNOWLEDGE


class TestTemplates:
    def test_todos_canais_tem_templates(self):
        for channel in ("whatsapp", "instagram", "linkedin", "email"):
            templates = OPENING_TEMPLATES.get(channel, [])
            assert len(templates) > 0, f"Sem templates para {channel}"

    def test_todos_followups_tem_templates(self):
        for num in (1, 2, 3):
            templates = FOLLOWUP_TEMPLATES.get(num, [])
            assert len(templates) > 0, f"Sem templates para followup {num}"

    def test_templates_contem_placeholder_name(self):
        for channel, templates in OPENING_TEMPLATES.items():
            for t in templates:
                assert "{name}" in t, f"Template sem {{name}} em {channel}: {t[:50]}"

    def test_objection_responses_not_empty(self):
        for objection_type, responses in OBJECTION_RESPONSES.items():
            assert len(responses) >= 2, f"Poucas respostas para {objection_type}"


class TestDetection:
    @pytest.mark.parametrize("msg,expected", [
        ("quero muito marcar uma reunião", True),
        ("pode agendar", True),
        ("sim, topei", True),
        ("bora", True),
        ("não tenho interesse", False),
        ("agora não", False),
    ])
    def test_positive_intent(self, msg, expected):
        assert detect_positive_intent(msg) == expected

    @pytest.mark.parametrize("msg,expected", [
        ("não quero mais mensagens", True),
        ("para de me contactar", True),
        ("nao quero receber mais", True),
        ("tudo bem, pode continuar", False),
        ("vamos conversar", False),
    ])
    def test_opt_out(self, msg, expected):
        assert detect_opt_out(msg) == expected

    @pytest.mark.parametrize("msg,expected_type", [
        ("não tenho dinheiro pra investir", "sem_dinheiro"),
        ("já tenho gerente no Bradesco", "gerente_banco"),
        ("não tenho tempo agora", "sem_tempo"),
        ("quanto custa isso?", "quanto_custa"),
        ("parece fraude", "desconfianca"),
        ("olá, como vai?", None),
    ])
    def test_objection_detection(self, msg, expected_type):
        result = detect_objection(msg)
        assert result == expected_type


class TestObjectionResponses:
    def test_resposta_sem_dinheiro_menciona_organizacao(self):
        resp = get_objection_response("sem_dinheiro")
        assert any(w in resp.lower() for w in ["organização", "organiz", "gratuita", "gratuito"])

    def test_resposta_gerente_banco_menciona_independencia(self):
        resp = get_objection_response("gerente_banco")
        assert any(w in resp.lower() for w in ["banco", "interesse", "metas"])

    def test_resposta_sem_tempo_menciona_online(self):
        resp = get_objection_response("sem_tempo")
        assert any(w in resp.lower() for w in ["online", "30 min", "30 minutos", "agenda"])

    def test_resposta_desconfianca_menciona_gratuita(self):
        resp = get_objection_response("desconfianca")
        assert any(w in resp.lower() for w in ["gratuita", "gratuito", "compromisso", "análise"])

    def test_resposta_desconhecida_retorna_fallback(self):
        resp = get_objection_response("objecao_inexistente_xyz")
        assert len(resp) > 20  # fallback não está vazio
