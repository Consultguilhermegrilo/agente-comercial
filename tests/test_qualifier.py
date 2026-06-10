"""Testes unitários para o módulo de qualificação de leads."""
import pytest
from prospecting.qualifier import (
    QualificationResult,
    build_lead_context,
    qualify_lead,
    score_lead_list,
    _detect_life_moment,
    detect_objection,
)
# Importar detect_objection de persona para não duplicar lógica
from core.persona import detect_objection


class TestQualifyLead:
    def test_medico_qualificado(self):
        result = qualify_lead(
            name="João Silva",
            bio="Médico cardiologista com consultório próprio em SP",
            title="Médico Cardiologista",
        )
        assert result.is_qualified
        assert result.score >= 30
        assert result.profession is not None

    def test_ceo_qualificado(self):
        result = qualify_lead(
            bio="CEO de startup de tecnologia",
            title="CEO",
            company="TechStartup LTDA",
        )
        assert result.is_qualified
        assert result.score >= 30

    def test_estudante_nao_qualificado(self):
        result = qualify_lead(
            bio="Estudante de engenharia na USP",
            title="Estudante",
        )
        assert not result.is_qualified

    def test_conta_privada_penaliza(self):
        result_public = qualify_lead(
            bio="Advogado societário sócio do escritório",
            is_private=False,
        )
        result_private = qualify_lead(
            bio="Advogado societário sócio do escritório",
            is_private=True,
        )
        assert result_public.score > result_private.score

    def test_conta_ativa_pontua(self):
        result_active = qualify_lead(bio="Engenheiro sênior", posts_count=50)
        result_inactive = qualify_lead(bio="Engenheiro sênior", posts_count=0)
        assert result_active.score > result_inactive.score

    def test_empresa_identificada(self):
        result = qualify_lead(bio="CEO e sócio fundador, CNPJ ativo, PME")
        assert result.is_company

    def test_score_list_ordenado(self):
        leads = [
            {"name": "Maria", "bio": "estudante", "title": "", "company": "", "channel_id": "m1"},
            {"name": "José", "bio": "médico cardiologista com consultório", "title": "Médico", "company": "", "channel_id": "j1"},
            {"name": "Ana", "bio": "CEO startup", "title": "CEO", "company": "TechCo", "channel_id": "a1"},
        ]
        qualified = score_lead_list(leads)
        assert len(qualified) == 2
        assert qualified[0]["score"] >= qualified[1]["score"]


class TestDetectLifeMoment:
    def test_filho_recente(self):
        assert _detect_life_moment("acabei de ter um bebê lindo") == "filho_recente"

    def test_casamento(self):
        assert _detect_life_moment("me casei no mês passado") == "casamento"

    def test_imovel(self):
        assert _detect_life_moment("acabei de financiar meu primeiro imóvel") == "imovel"

    def test_empresa_aberta(self):
        assert _detect_life_moment("abri minha empresa, tenho CNPJ agora") == "empresa_aberta"

    def test_nenhum_momento(self):
        assert _detect_life_moment("trabalhando muito hoje") is None


class TestBuildLeadContext:
    def test_contexto_completo(self):
        ctx = build_lead_context(
            bio="Médico pediatra em Campinas",
            title="Médico",
            company="Clínica ABC",
            life_moment="filho_recente",
        )
        assert "Médico" in ctx
        assert "Clínica ABC" in ctx
        assert "filho" in ctx.lower()

    def test_contexto_vazio(self):
        ctx = build_lead_context()
        assert ctx == ""
