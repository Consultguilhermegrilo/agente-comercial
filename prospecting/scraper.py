"""
Busca automática de leads por canal.
Orquestra o scraping do Instagram, LinkedIn e enriquecimento de e-mails.
"""
import asyncio
import random
from typing import Optional

from loguru import logger

from core.memory import Channel, Lead, LeadStatus, SessionLocal, upsert_lead
from prospecting.qualifier import qualify_lead, build_lead_context, score_lead_list

# Hashtags alvo para Instagram
INSTAGRAM_HASHTAGS = [
    "independenciafinanceira",
    "educacaofinanceira",
    "empreendedorismo",
    "investimentos",
    "liberdadefinanceira",
    "vidafinanceira",
    "planejamentofinanceiro",
    "finanças",
    "investidor",
    "rendapassiva",
]

# Perfis para extrair seguidores
INSTAGRAM_SOURCE_PROFILES = [
    "w1consultoria",
]

# Queries para o LinkedIn
LINKEDIN_SEARCH_QUERIES = [
    "diretor financeiro São Paulo",
    "CEO PME Brasil",
    "médico especialista São Paulo",
    "advogado sócio São Paulo",
    "engenheiro sênior Brasil",
    "empresário sócio fundador Brasil",
    "CFO diretor financeiro Brasil",
    "dentista clínica própria",
    "contador sócio escritório contábil",
]


# ── Instagram Scraping ────────────────────────────────────────────────────────

async def scrape_instagram_hashtag(
    hashtag: str,
    limit: int = 15,
) -> list[dict]:
    try:
        from channels.instagram import get_hashtag_users
        users = await get_hashtag_users(hashtag, limit=limit)
        logger.info(f"Hashtag #{hashtag}: {len(users)} perfis coletados")
        return users
    except Exception as e:
        logger.error(f"Erro no scraping da hashtag #{hashtag}: {e}")
        return []


async def scrape_instagram_followers(profile: str, limit: int = 30) -> list[dict]:
    try:
        from channels.instagram import get_profile_followers, get_user_profile
        follower_stubs = await get_profile_followers(profile, limit=limit)
        enriched = []
        for stub in follower_stubs:
            profile_data = await get_user_profile(stub["username"])
            if profile_data:
                enriched.append(profile_data)
            await asyncio.sleep(random.uniform(5, 12))
        logger.info(f"Seguidores de @{profile}: {len(enriched)} perfis enriquecidos")
        return enriched
    except Exception as e:
        logger.error(f"Erro ao scrape seguidores de {profile}: {e}")
        return []


async def run_instagram_prospecting(max_new_leads: int = 25) -> int:
    """Executa o ciclo completo de prospecção no Instagram."""
    all_candidates = []

    # Coletar de hashtags (amostra aleatória para variar)
    selected_hashtags = random.sample(INSTAGRAM_HASHTAGS, min(3, len(INSTAGRAM_HASHTAGS)))
    for hashtag in selected_hashtags:
        users = await scrape_instagram_hashtag(hashtag, limit=20)
        for u in users:
            u["source_hashtag"] = hashtag
        all_candidates.extend(users)
        await asyncio.sleep(random.uniform(30, 60))

    # Coletar seguidores de perfis fonte
    for profile in INSTAGRAM_SOURCE_PROFILES[:1]:
        followers = await scrape_instagram_followers(profile, limit=20)
        for f in followers:
            f["source_profile"] = profile
        all_candidates.extend(followers)
        await asyncio.sleep(random.uniform(30, 60))

    # Qualificar
    qualified = score_lead_list(all_candidates)
    logger.info(f"Instagram: {len(all_candidates)} candidatos → {len(qualified)} qualificados")

    saved = await _save_qualified_leads(qualified, Channel.INSTAGRAM, max_new_leads)
    return saved


# ── LinkedIn Scraping ─────────────────────────────────────────────────────────

async def run_linkedin_prospecting(max_new_leads: int = 20) -> int:
    try:
        from channels.linkedin import search_linkedin_leads, get_profile_details
    except ImportError:
        logger.error("Módulo LinkedIn não disponível")
        return 0

    all_candidates = []
    selected_queries = random.sample(LINKEDIN_SEARCH_QUERIES, min(3, len(LINKEDIN_SEARCH_QUERIES)))

    for query in selected_queries:
        leads = await search_linkedin_leads(query, limit=15)
        all_candidates.extend(leads)
        await asyncio.sleep(random.uniform(20, 45))

    qualified = score_lead_list(all_candidates)
    logger.info(f"LinkedIn: {len(all_candidates)} candidatos → {len(qualified)} qualificados")

    saved = await _save_qualified_leads(qualified, Channel.LINKEDIN, max_new_leads)
    return saved


# ── Salvar leads no banco ─────────────────────────────────────────────────────

async def _save_qualified_leads(
    qualified: list[dict],
    channel: Channel,
    max_new: int = 50,
) -> int:
    db = SessionLocal()
    saved = 0
    try:
        for lead_data in qualified[:max_new]:
            name = lead_data.get("name", "").strip()
            channel_id = lead_data.get("channel_id", "").strip()

            if not name or not channel_id:
                continue

            # Verificar se já existe
            existing = (
                db.query(Lead)
                .filter(Lead.channel == channel, Lead.channel_id == channel_id)
                .first()
            )
            if existing:
                continue

            lead, created = upsert_lead(
                db=db,
                name=name,
                channel=channel,
                channel_id=channel_id,
                phone=lead_data.get("phone"),
                email=lead_data.get("email"),
                score=lead_data.get("score", 0),
                is_company=lead_data.get("is_company", False),
                life_moment=lead_data.get("life_moment"),
                profession=lead_data.get("profession"),
                bio=lead_data.get("bio", ""),
                profile_context=lead_data.get("profile_context", ""),
                source_hashtag=lead_data.get("source_hashtag"),
                source_profile=lead_data.get("source_profile"),
                notes=f"Lead captado via {channel.value} - score: {lead_data.get('score', 0)}",
            )
            if created:
                saved += 1

    finally:
        db.close()

    logger.info(f"{channel.value}: {saved} novos leads salvos no banco")
    return saved


# ── Pipeline completo ─────────────────────────────────────────────────────────

async def run_full_prospecting_cycle() -> dict:
    """Executa o ciclo completo de prospecção em todos os canais."""
    logger.info("Iniciando ciclo de prospecção")

    results = {
        "instagram": 0,
        "linkedin": 0,
        "total": 0,
    }

    try:
        ig_count = await run_instagram_prospecting(max_new_leads=20)
        results["instagram"] = ig_count
        await asyncio.sleep(random.uniform(60, 120))
    except Exception as e:
        logger.error(f"Erro na prospecção Instagram: {e}")

    try:
        li_count = await run_linkedin_prospecting(max_new_leads=15)
        results["linkedin"] = li_count
    except Exception as e:
        logger.error(f"Erro na prospecção LinkedIn: {e}")

    results["total"] = results["instagram"] + results["linkedin"]
    logger.info(f"Ciclo de prospecção concluído: {results}")
    return results
