"""
Scoring e qualificação de leads.
Determina o ICP (Ideal Customer Profile) para a W1 Consultoria.
"""
import re
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class QualificationResult:
    score: int = 0
    is_qualified: bool = False
    is_company: bool = False
    life_moment: Optional[str] = None
    profession: Optional[str] = None
    signals: list[str] = field(default_factory=list)


# ── Indicadores positivos ─────────────────────────────────────────────────────

HIGH_VALUE_TITLES = [
    "diretor", "gerente", "sócio", "ceo", "cfo", "coo", "cto",
    "partner", "head of", "fundador", "founder", "presidente",
    "superintendente", "vice-presidente", "vp",
]

PROFESSIONAL_KEYWORDS = [
    "médico", "médica", "dr.", "dra.", "doutor", "doutora",
    "advogado", "advogada", "engenheiro", "engenheira",
    "dentista", "arquiteto", "arquiteta", "contador", "contadora",
    "economista", "psicólogo", "psicóloga", "fisioterapeuta",
    "nutricionista", "farmacêutico", "veterinário",
]

ENTREPRENEURSHIP_KEYWORDS = [
    "empresário", "empresária", "empreendedor", "empreendedora",
    "dono", "dona de negócio", "ceo", "founder", "co-founder",
    "startup", "meu negócio", "minha empresa",
]

LIFE_MOMENT_PATTERNS = {
    "filho_recente": [
        r"\bbebê\b", r"\brecém.nasc", r"\bgestante\b", r"\bgrávida\b",
        r"\bmaternidade\b", r"\bpaternidade\b", r"\bfilho recém\b",
        r"\bnascimento\b", r"\bchá de bebê\b",
    ],
    "casamento": [
        r"\bcasamento\b", r"\bnoiva\b", r"\bnoivo\b", r"\bcasei\b",
        r"\bme casei\b", r"\bnewlywed\b", r"\blua de mel\b",
    ],
    "imovel": [
        r"\bimóvel\b", r"\bcomprei.*casa\b", r"\bcomprei.*apê\b",
        r"\bfinanciei\b", r"\bfinanciamento\b", r"\bchave.*casa\b",
        r"\bnova casa\b", r"\bnovo apê\b", r"\bconstrução\b",
    ],
    "promocao": [
        r"\bpromoção\b", r"\bfui promovido\b", r"\bnova posição\b",
        r"\bnova vaga\b", r"\bnovo emprego\b", r"\baumento de salário\b",
    ],
    "heranca": [
        r"\bherança\b", r"\binventário\b", r"\bsuccession\b",
        r"\bfaleceu\b", r"\bespólio\b",
    ],
    "aposentadoria": [
        r"\baposentadoria\b", r"\baposentar\b", r"\bprevidência\b",
        r"\bFIRE\b", r"\bindependência financeira\b",
    ],
    "empresa_aberta": [
        r"\babri.*empresa\b", r"\babri.*negócio\b", r"\bCNPJ\b",
        r"\bMEI\b", r"\bpj\b", r"\bconstituição de empresa\b",
        r"\bholding\b",
    ],
}

FINANCIAL_INTEREST_KEYWORDS = [
    "investimento", "investir", "renda passiva", "independência financeira",
    "patrimônio", "carteira", "tesouro direto", "ações", "fundos",
    "previdência", "seguro de vida", "planejamento financeiro",
    "consultoria financeira", "educação financeira", "dinheiro",
    "finanças pessoais", "organizar as finanças",
]

COMPANY_INDICATORS = [
    "ceo", "cfo", "sócio", "cnpj", "mei", "pj", "holding",
    "gestão empresarial", "fluxo de caixa", "dre", "balanço",
    "pme", "empresa", "negócio", "faturamento",
]

NEGATIVE_SIGNALS = [
    "estudante", "desempregado", "procurando emprego",
    "menor de idade", "criança", "adolescente",
]


# ── Pontuação ─────────────────────────────────────────────────────────────────

def qualify_lead(
    name: str = "",
    bio: str = "",
    title: str = "",
    company: str = "",
    posts_count: int = 0,
    is_private: bool = False,
) -> QualificationResult:
    result = QualificationResult()
    text = f"{bio} {title} {company}".lower()
    signals = []

    # Negativo: conta privada no Instagram (não podemos ver conteúdo)
    if is_private:
        result.score -= 10
        signals.append("conta_privada")

    # Negativo: indicadores de baixo perfil
    for neg in NEGATIVE_SIGNALS:
        if neg in text:
            result.score -= 20
            signals.append(f"negativo:{neg}")

    # Positivo: cargo de liderança / alto cargo
    for title_kw in HIGH_VALUE_TITLES:
        if title_kw in text:
            result.score += 30
            signals.append(f"cargo:{title_kw}")
            break

    # Positivo: profissional liberal
    for prof_kw in PROFESSIONAL_KEYWORDS:
        if prof_kw in text:
            result.score += 25
            result.profession = _extract_profession(text, PROFESSIONAL_KEYWORDS)
            signals.append(f"profissao:{prof_kw}")
            break

    # Positivo: empreendedor
    for empr_kw in ENTREPRENEURSHIP_KEYWORDS:
        if empr_kw in text:
            result.score += 20
            signals.append(f"empreendedor:{empr_kw}")
            break

    # Positivo: interesse financeiro explícito
    for fin_kw in FINANCIAL_INTEREST_KEYWORDS:
        if fin_kw in text:
            result.score += 15
            signals.append(f"interesse_financeiro:{fin_kw}")
            break

    # Positivo: indicadores de empresa (lead B2B)
    for comp_kw in COMPANY_INDICATORS:
        if comp_kw in text:
            result.is_company = True
            result.score += 20
            signals.append(f"empresa:{comp_kw}")
            break

    # Positivo: conta ativa (posts)
    if posts_count >= 10:
        result.score += 10
        signals.append("conta_ativa")
    elif posts_count >= 3:
        result.score += 5

    # Momento de vida
    life_moment = _detect_life_moment(bio)
    if life_moment:
        result.life_moment = life_moment
        result.score += 20
        signals.append(f"momento_vida:{life_moment}")

    result.signals = signals
    result.is_qualified = result.score >= 30
    return result


def _detect_life_moment(text: str) -> Optional[str]:
    text_lower = text.lower()
    for moment, patterns in LIFE_MOMENT_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, text_lower):
                return moment
    return None


def _extract_profession(text: str, keywords: list[str]) -> Optional[str]:
    for kw in keywords:
        if kw in text:
            return kw.capitalize()
    return None


def build_lead_context(
    bio: str = "",
    title: str = "",
    company: str = "",
    life_moment: Optional[str] = None,
) -> str:
    """Monta o contexto do perfil do lead para o prompt do GPT."""
    parts = []
    if title:
        parts.append(f"Cargo: {title}")
    if company:
        parts.append(f"Empresa: {company}")
    if bio:
        parts.append(f"Bio: {bio[:300]}")
    if life_moment:
        moment_labels = {
            "filho_recente": "acabou de ter um filho",
            "casamento": "se casou recentemente",
            "imovel": "comprou/financiou imóvel",
            "promocao": "foi promovido/novo emprego",
            "heranca": "recebeu herança",
            "aposentadoria": "pensa em aposentadoria/independência financeira",
            "empresa_aberta": "abriu empresa/negócio",
        }
        parts.append(f"Momento de vida: {moment_labels.get(life_moment, life_moment)}")
    return "\n".join(parts)


def score_lead_list(leads: list[dict]) -> list[dict]:
    """Pontua e ordena uma lista de leads. Retorna apenas qualificados."""
    qualified = []
    for lead in leads:
        result = qualify_lead(
            name=lead.get("name", ""),
            bio=lead.get("bio", ""),
            title=lead.get("title", ""),
            company=lead.get("company", ""),
            posts_count=lead.get("posts_count", 0),
            is_private=lead.get("is_private", False),
        )
        if result.is_qualified:
            lead["score"] = result.score
            lead["is_company"] = result.is_company
            lead["life_moment"] = result.life_moment
            lead["profession"] = result.profession
            lead["signals"] = result.signals
            lead["profile_context"] = build_lead_context(
                bio=lead.get("bio", ""),
                title=lead.get("title", ""),
                company=lead.get("company", ""),
                life_moment=result.life_moment,
            )
            qualified.append(lead)

    qualified.sort(key=lambda x: x["score"], reverse=True)
    return qualified
