"""
Ponto de entrada principal do Agente Comercial W1.
Inicializa o banco, os schedulers e mantém o loop de trabalho ativo.
"""
import asyncio
import random
import signal
import sys
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

from config.settings import ENVIRONMENT
from core.memory import init_db


def _setup_logging():
    logger.remove()
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        level="INFO" if ENVIRONMENT == "production" else "DEBUG",
    )
    logger.add(
        "logs/agente_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="14 days",
        level="DEBUG",
        encoding="utf-8",
    )


async def job_prospecting():
    """Ciclo de prospecção — busca novos leads no Instagram e LinkedIn."""
    logger.info("Job: iniciando ciclo de prospecção")
    try:
        from prospecting.scraper import run_full_prospecting_cycle
        result = await run_full_prospecting_cycle()
        logger.info(f"Job prospecção concluído: {result}")
    except Exception as e:
        logger.error(f"Job prospecção falhou: {e}")
        try:
            from notifications.notifier import notify_error
            await notify_error("Job prospecção", str(e))
        except Exception:
            pass


async def job_approach():
    """Abordagem inicial de leads NOVOS."""
    logger.info("Job: processando abordagens iniciais")
    try:
        from scheduler.campaign import process_new_leads_batch
        result = await process_new_leads_batch(batch_size=8)
        logger.info(f"Job abordagem concluído: {result}")
    except Exception as e:
        logger.error(f"Job abordagem falhou: {e}")


async def job_followup():
    """Follow-ups automáticos por cadência."""
    logger.info("Job: processando follow-ups")
    try:
        from scheduler.followup import process_followups_batch
        result = await process_followups_batch()
        logger.info(f"Job follow-up concluído: {result}")
    except Exception as e:
        logger.error(f"Job follow-up falhou: {e}")


async def job_daily_summary():
    """Resumo diário enviado ao Guilherme às 19h."""
    logger.info("Job: gerando resumo diário")
    try:
        from core.memory import SessionLocal, Lead, LeadStatus, Message
        from datetime import timezone, timedelta
        from notifications.notifier import notify_daily_summary

        db = SessionLocal()
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0)

        stats = {
            "new_leads": db.query(Lead).filter(Lead.created_at >= today_start).count(),
            "approached": db.query(Lead).filter(Lead.approached_at >= today_start).count(),
            "meetings_scheduled": db.query(Lead).filter(
                Lead.status == LeadStatus.REUNIAO_AGENDADA,
                Lead.updated_at >= today_start,
            ).count(),
            "crm_blocked": db.query(Lead).filter(
                Lead.status == LeadStatus.CRM_BLOQUEADO
            ).count(),
            "messages_today": db.query(Message).filter(
                Message.created_at >= today_start,
                Message.direction == "out",
            ).count(),
            "responses_received": db.query(Message).filter(
                Message.created_at >= today_start,
                Message.direction == "in",
            ).count(),
        }
        db.close()

        await notify_daily_summary(stats)
    except Exception as e:
        logger.error(f"Job resumo diário falhou: {e}")


def _setup_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="America/Sao_Paulo")

    # Prospecção: 2x por dia (9h e 14h, dias úteis)
    scheduler.add_job(
        job_prospecting,
        CronTrigger(day_of_week="mon-fri", hour="9,14", minute=0),
        id="prospecting",
        replace_existing=True,
        max_instances=1,
    )

    # Abordagem: a cada hora em horário comercial
    scheduler.add_job(
        job_approach,
        CronTrigger(day_of_week="mon-fri", hour="9-18", minute=30),
        id="approach",
        replace_existing=True,
        max_instances=1,
    )

    # Follow-up: 2x por dia (10h e 16h)
    scheduler.add_job(
        job_followup,
        CronTrigger(day_of_week="mon-fri", hour="10,16", minute=0),
        id="followup",
        replace_existing=True,
        max_instances=1,
    )

    # Resumo diário ao Guilherme: 19h
    scheduler.add_job(
        job_daily_summary,
        CronTrigger(day_of_week="mon-fri", hour=19, minute=0),
        id="daily_summary",
        replace_existing=True,
    )

    return scheduler


async def main():
    _setup_logging()
    logger.info("=" * 60)
    logger.info("Agente Comercial W1 — iniciando")
    logger.info(f"Ambiente: {ENVIRONMENT}")
    logger.info("=" * 60)

    # Inicializar banco de dados
    init_db()
    logger.info("Banco de dados inicializado")

    scheduler = _setup_scheduler()
    scheduler.start()
    logger.info("Scheduler iniciado")

    # Graceful shutdown
    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()

    def _shutdown(signum, frame):
        logger.info(f"Sinal {signum} recebido — encerrando agente...")
        scheduler.shutdown(wait=False)
        stop_event.set()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info("Agente comercial W1 em execução. Pressione Ctrl+C para encerrar.")

    await stop_event.wait()
    logger.info("Agente encerrado com sucesso")


if __name__ == "__main__":
    asyncio.run(main())
