"""
Follow-up automático com cadência configurável.
Processa leads SEM_RESPOSTA e avança no funil.
"""
import asyncio
import random
from datetime import datetime, timedelta, timezone

from loguru import logger

from config.settings import FOLLOWUP_DAYS
from core.agent import send_followup
from core.memory import (
    Channel,
    Lead,
    LeadStatus,
    SessionLocal,
    get_agent_state,
    update_lead_status,
)


def _days_since_last_message(lead: Lead) -> int:
    if not lead.last_message_at:
        return 999
    last = lead.last_message_at
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - last
    return delta.days


async def process_followups_batch() -> dict:
    """
    Processa todos os leads que precisam de follow-up hoje.
    """
    db = SessionLocal()
    results = {"sent": 0, "archived": 0, "skipped": 0, "errors": 0}

    try:
        if get_agent_state(db, "agent_paused"):
            logger.info("Agente pausado — follow-ups cancelados")
            return results

        days = FOLLOWUP_DAYS  # ex: [3, 7, 14]

        # Leads que precisam de follow-up 1 (dia 3, status ABORDADO)
        fu1_threshold = datetime.now(timezone.utc) - timedelta(days=days[0])
        fu1_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.ABORDADO,
                Lead.opt_out == False,
                Lead.last_message_at <= fu1_threshold,
            )
            .all()
        )

        # Leads que precisam de follow-up 2 (dia 7, status FOLLOW_UP_1)
        fu2_threshold = datetime.now(timezone.utc) - timedelta(days=days[1] - days[0])
        fu2_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.FOLLOW_UP_1,
                Lead.opt_out == False,
                Lead.last_message_at <= fu2_threshold,
            )
            .all()
        )

        # Leads que precisam de follow-up 3 (dia 14, status FOLLOW_UP_2)
        fu3_threshold = datetime.now(timezone.utc) - timedelta(days=days[2] - days[1])
        fu3_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.FOLLOW_UP_2,
                Lead.opt_out == False,
                Lead.last_message_at <= fu3_threshold,
            )
            .all()
        )

        # Leads para arquivar (FOLLOW_UP_3 sem resposta há mais de 3 dias)
        archive_threshold = datetime.now(timezone.utc) - timedelta(days=3)
        archive_leads = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.FOLLOW_UP_3,
                Lead.opt_out == False,
                Lead.last_message_at <= archive_threshold,
            )
            .all()
        )

        all_followup_tasks = [
            (fu1_leads, 1),
            (fu2_leads, 2),
            (fu3_leads, 3),
        ]

        for leads, followup_num in all_followup_tasks:
            for lead in leads:
                try:
                    success = await send_followup(lead, followup_num)
                    if success:
                        results["sent"] += 1
                    else:
                        results["skipped"] += 1
                    await asyncio.sleep(random.uniform(10, 30))
                except Exception as e:
                    logger.error(f"Erro no follow-up {followup_num} para lead {lead.id}: {e}")
                    results["errors"] += 1

        # Arquivar leads que esgotaram follow-ups
        for lead in archive_leads:
            update_lead_status(db, lead.id, LeadStatus.ARQUIVADO)
            results["archived"] += 1
            logger.info(f"Lead {lead.name} arquivado após follow-ups esgotados")

    finally:
        db.close()

    logger.info(f"Follow-ups processados: {results}")
    return results


async def reactivate_stale_leads(days_stale: int = 30) -> int:
    """
    Reativa leads ARQUIVADOS que ficaram sem contato por muito tempo.
    Útil para sazonalidade (ex: leads arquivados no verão, reativados em janeiro).
    """
    db = SessionLocal()
    reactivated = 0
    try:
        if get_agent_state(db, "agent_paused"):
            return 0

        threshold = datetime.now(timezone.utc) - timedelta(days=days_stale)
        stale = (
            db.query(Lead)
            .filter(
                Lead.status == LeadStatus.ARQUIVADO,
                Lead.opt_out == False,
                Lead.last_message_at <= threshold,
            )
            .limit(50)
            .all()
        )

        for lead in stale:
            update_lead_status(db, lead.id, LeadStatus.NOVO)
            reactivated += 1

        logger.info(f"{reactivated} leads reativados após {days_stale} dias")
        return reactivated
    finally:
        db.close()
