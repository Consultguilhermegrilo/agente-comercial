"""
Cadência de abordagem por estágio.
Processa leads NOVOS e envia abordagem inicial respeitando limites diários.
"""
import asyncio
import random
from datetime import datetime, timezone

from loguru import logger

from config.settings import (
    EMAIL_DAILY_LIMIT,
    INSTAGRAM_DAILY_DM_LIMIT,
    LINKEDIN_DAILY_CONNECTION_LIMIT,
    WHATSAPP_DAILY_MESSAGE_LIMIT,
)
from core.agent import approach_lead
from core.memory import (
    Channel,
    Lead,
    LeadStatus,
    SessionLocal,
    get_daily_count,
    get_agent_state,
)


def _channel_limit(channel: Channel) -> int:
    limits = {
        Channel.WHATSAPP: WHATSAPP_DAILY_MESSAGE_LIMIT,
        Channel.INSTAGRAM: INSTAGRAM_DAILY_DM_LIMIT,
        Channel.LINKEDIN: LINKEDIN_DAILY_CONNECTION_LIMIT,
        Channel.EMAIL: EMAIL_DAILY_LIMIT,
    }
    return limits.get(channel, 50)


async def process_new_leads_batch(batch_size: int = 10) -> dict:
    """
    Processa um lote de leads NOVOS — envia abordagem inicial.
    Respeita limites diários por canal.
    """
    db = SessionLocal()
    results = {"approached": 0, "skipped": 0, "errors": 0}

    try:
        if get_agent_state(db, "agent_paused"):
            logger.info("Agente pausado — batch de abordagem cancelado")
            return results

        # Buscar leads novos ordenados por score desc
        new_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.NOVO,
                Lead.opt_out == False,
            )
            .order_by(Lead.score.desc(), Lead.created_at.asc())
            .limit(batch_size * 3)  # buscar mais para compensar limite de canal
            .all()
        )

        approached_by_channel: dict[Channel, int] = {}

        for lead in new_leads:
            if results["approached"] >= batch_size:
                break

            daily_count = get_daily_count(db, lead.channel)
            limit = _channel_limit(lead.channel)

            if daily_count >= limit:
                results["skipped"] += 1
                continue

            channel_approached = approached_by_channel.get(lead.channel, 0)
            if channel_approached >= max(1, batch_size // 3):
                results["skipped"] += 1
                continue

            try:
                success = await approach_lead(lead)
                if success:
                    results["approached"] += 1
                    approached_by_channel[lead.channel] = channel_approached + 1
                else:
                    results["skipped"] += 1

                # Delay entre abordagens
                await asyncio.sleep(random.uniform(5, 15))

            except Exception as e:
                logger.error(f"Erro ao abordar lead {lead.id}: {e}")
                results["errors"] += 1

    finally:
        db.close()

    logger.info(f"Batch de abordagem: {results}")
    return results


async def process_linkedin_connections_batch(batch_size: int = 5) -> dict:
    """
    Envia convites de conexão no LinkedIn para leads novos.
    LinkedIn tem política mais restritiva — batch menor.
    """
    db = SessionLocal()
    results = {"connected": 0, "skipped": 0, "errors": 0}

    try:
        from channels.linkedin import send_connection_request

        if get_agent_state(db, "agent_paused"):
            return results

        daily_count = get_daily_count(db, Channel.LINKEDIN)
        if daily_count >= LINKEDIN_DAILY_CONNECTION_LIMIT:
            logger.warning("Limite diário de conexões LinkedIn atingido")
            return results

        linkedin_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.NOVO,
                Lead.channel == Channel.LINKEDIN,
                Lead.opt_out == False,
            )
            .order_by(Lead.score.desc())
            .limit(batch_size)
            .all()
        )

        for lead in linkedin_leads:
            try:
                note = (
                    f"Olá {lead.name.split()[0]}! Vi seu perfil e achei que poderíamos ter uma boa conversa. "
                    f"Trabalho com o {lead.channel.value} e adoraria te conhecer."
                )
                success = await send_connection_request(lead.channel_id, note=note[:300])

                if success:
                    results["connected"] += 1
                    # LinkedIn: aguardar 24h antes de enviar mensagem após conectar
                    # O status permanece NOVO até o follow-up enviar a mensagem
                    from core.memory import update_lead_status
                    update_lead_status(db, lead.id, LeadStatus.ABORDADO)

                await asyncio.sleep(random.uniform(30, 90))

            except Exception as e:
                logger.error(f"Erro ao conectar LinkedIn {lead.id}: {e}")
                results["errors"] += 1

    finally:
        db.close()

    logger.info(f"Conexões LinkedIn: {results}")
    return results
