"""
Lógica principal do agente — orquestração central de todas as ações.
"""
import asyncio
import random
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from config.settings import (
    AGENT_PAUSED,
    HUMAN_DELAY_MAX,
    HUMAN_DELAY_MIN,
)
from core.memory import (
    Channel,
    Lead,
    LeadStatus,
    SessionLocal,
    get_conversation_history,
    get_daily_count,
    increment_daily_counter,
    save_message,
    update_lead_status,
    get_agent_state,
    set_agent_state,
)
from core.persona import (
    detect_objection,
    detect_opt_out,
    detect_positive_intent,
    generate_response,
    get_confirmation_message,
    get_followup_message,
    get_opening_message,
    get_objection_response,
    get_scheduling_message,
)


def _is_paused(db) -> bool:
    overridden = get_agent_state(db, "agent_paused")
    if overridden is not None:
        return bool(overridden)
    return AGENT_PAUSED


async def human_delay() -> None:
    seconds = random.uniform(HUMAN_DELAY_MIN, HUMAN_DELAY_MAX)
    logger.debug(f"Delay humano: {seconds:.1f}s")
    await asyncio.sleep(seconds)


def _channel_limit(channel: Channel) -> int:
    from config.settings import (
        EMAIL_DAILY_LIMIT,
        INSTAGRAM_DAILY_DM_LIMIT,
        LINKEDIN_DAILY_CONNECTION_LIMIT,
        WHATSAPP_DAILY_MESSAGE_LIMIT,
    )
    limits = {
        Channel.WHATSAPP: WHATSAPP_DAILY_MESSAGE_LIMIT,
        Channel.INSTAGRAM: INSTAGRAM_DAILY_DM_LIMIT,
        Channel.LINKEDIN: LINKEDIN_DAILY_CONNECTION_LIMIT,
        Channel.EMAIL: EMAIL_DAILY_LIMIT,
    }
    return limits.get(channel, 50)


async def _send_via_channel(lead: Lead, message: str) -> bool:
    """Despacha a mensagem pelo canal correto."""
    try:
        if lead.channel == Channel.WHATSAPP:
            from channels.whatsapp import send_whatsapp_message
            return await send_whatsapp_message(lead.phone or lead.channel_id, message)

        elif lead.channel == Channel.INSTAGRAM:
            from channels.instagram import send_instagram_dm
            return await send_instagram_dm(lead.channel_id, message)

        elif lead.channel == Channel.LINKEDIN:
            from channels.linkedin import send_linkedin_message
            return await send_linkedin_message(lead.channel_id, message)

        elif lead.channel == Channel.EMAIL:
            from channels.email_channel import send_email
            return await send_email(
                to_email=lead.email or lead.channel_id,
                to_name=lead.name,
                body=message,
            )
    except Exception as e:
        logger.error(f"Erro ao enviar mensagem para lead {lead.id}: {e}")
        return False

    return False


async def approach_lead(lead: Lead) -> bool:
    """Envia a mensagem inicial de abordagem para um lead NOVO."""
    db = SessionLocal()
    try:
        if _is_paused(db):
            logger.info("Agente pausado — abordagem cancelada")
            return False

        daily_count = get_daily_count(db, lead.channel)
        limit = _channel_limit(lead.channel)
        if daily_count >= limit:
            logger.warning(f"Limite diário atingido para {lead.channel.value} ({daily_count}/{limit})")
            return False

        message = get_opening_message(lead.channel.value, lead.name)

        await human_delay()

        success = await _send_via_channel(lead, message)
        if not success:
            return False

        increment_daily_counter(db, lead.channel)
        save_message(db, lead.id, lead.channel, "out", message)
        update_lead_status(db, lead.id, LeadStatus.ABORDADO)
        db.query(Lead).filter(Lead.id == lead.id).update(
            {"approached_at": datetime.now(timezone.utc)}
        )
        db.commit()

        logger.info(f"Lead {lead.name} abordado via {lead.channel.value}")
        return True

    finally:
        db.close()


async def send_followup(lead: Lead, followup_number: int) -> bool:
    """Envia follow-up conforme a cadência definida."""
    db = SessionLocal()
    try:
        if _is_paused(db):
            return False

        daily_count = get_daily_count(db, lead.channel)
        if daily_count >= _channel_limit(lead.channel):
            logger.warning(f"Limite diário atingido para {lead.channel.value}")
            return False

        if followup_number >= 3:
            message = get_followup_message(3, lead.name)
            next_status = LeadStatus.FOLLOW_UP_3
        elif followup_number == 2:
            message = get_followup_message(2, lead.name)
            next_status = LeadStatus.FOLLOW_UP_2
        else:
            message = get_followup_message(1, lead.name)
            next_status = LeadStatus.FOLLOW_UP_1

        await human_delay()

        success = await _send_via_channel(lead, message)
        if not success:
            return False

        increment_daily_counter(db, lead.channel)
        save_message(db, lead.id, lead.channel, "out", message)
        update_lead_status(db, lead.id, next_status)
        db.query(Lead).filter(Lead.id == lead.id).update(
            {"followup_count": lead.followup_count + 1}
        )
        db.commit()

        logger.info(f"Follow-up {followup_number} enviado para {lead.name}")
        return True

    finally:
        db.close()


async def handle_incoming_message(
    lead: Lead,
    message: str,
    channel: Channel,
) -> Optional[str]:
    """
    Processa mensagem recebida do lead e decide a ação.
    Retorna a resposta enviada (ou None em caso de falha).
    """
    db = SessionLocal()
    try:
        save_message(db, lead.id, channel, "in", message)

        # opt-out
        if detect_opt_out(message):
            db.query(Lead).filter(Lead.id == lead.id).update({"opt_out": True})
            db.commit()
            update_lead_status(db, lead.id, LeadStatus.OPT_OUT)
            opt_out_msg = "Entendido! Não vou mais te contactar. Se mudar de ideia, é só me chamar 😊"
            await human_delay()
            await _send_via_channel(lead, opt_out_msg)
            save_message(db, lead.id, channel, "out", opt_out_msg)
            logger.info(f"Lead {lead.name} optou por sair")
            return opt_out_msg

        # Atualizar status para respondeu positivo/negativo
        if detect_positive_intent(message):
            update_lead_status(db, lead.id, LeadStatus.RESPONDEU_POSITIVO)
        else:
            if lead.status not in (LeadStatus.RESPONDEU_POSITIVO, LeadStatus.QUALIFICADO,
                                   LeadStatus.CRM_LIVRE, LeadStatus.BUSCANDO_HORARIO):
                update_lead_status(db, lead.id, LeadStatus.RESPONDEU_POSITIVO)

        # Verificar objeção
        objection_type = detect_objection(message)
        if objection_type and lead.status not in (
            LeadStatus.BUSCANDO_HORARIO, LeadStatus.REUNIAO_AGENDADA
        ):
            response = get_objection_response(objection_type)
            await human_delay()
            await _send_via_channel(lead, response)
            save_message(db, lead.id, channel, "out", response)
            return response

        # Lead quer agendar
        if detect_positive_intent(message) and lead.status in (
            LeadStatus.RESPONDEU_POSITIVO, LeadStatus.QUALIFICADO, LeadStatus.CRM_LIVRE
        ):
            return await _handle_scheduling_flow(lead, db)

        # Conversa em andamento via GPT-4o
        history = get_conversation_history(db, lead.id)
        lead_context = lead.profile_context or lead.bio or ""
        response = await generate_response(
            channel=channel.value,
            lead_name=lead.name,
            message=message,
            history=history,
            lead_context=lead_context,
            life_moment=lead.life_moment,
        )

        await human_delay()
        await _send_via_channel(lead, response)
        save_message(db, lead.id, channel, "out", response)

        # Checar novamente se a resposta gerada indica interesse em agendar
        if detect_positive_intent(response) and "agenda" in response.lower():
            pass  # próxima mensagem do lead vai disparar o scheduling

        return response

    finally:
        db.close()


async def _handle_scheduling_flow(lead: Lead, db) -> Optional[str]:
    """Busca slots no Google Calendar e oferta ao lead."""
    try:
        from calendar.google_cal import get_available_slots
        from crm.w1nner import verify_and_register_lead

        update_lead_status(db, lead.id, LeadStatus.VERIFICANDO_CRM)

        # Verificar CRM W1nner antes de agendar
        crm_result = await verify_and_register_lead(lead)
        if not crm_result["success"]:
            if crm_result.get("blocked"):
                update_lead_status(db, lead.id, LeadStatus.CRM_BLOQUEADO)
                db.query(Lead).filter(Lead.id == lead.id).update({
                    "crm_blocked": True,
                    "crm_consultant": crm_result.get("consultant"),
                    "crm_consultant_phone": crm_result.get("consultant_phone"),
                    "crm_leader": crm_result.get("leader"),
                    "crm_checked": True,
                })
                db.commit()

                from notifications.notifier import notify_crm_blocked
                await notify_crm_blocked(lead, crm_result)

                update_lead_status(db, lead.id, LeadStatus.AGUARDANDO_GUILHERME)
                logger.warning(f"Lead {lead.name} bloqueado no W1nner")
                return None

        db.query(Lead).filter(Lead.id == lead.id).update({"crm_checked": True})
        db.commit()
        update_lead_status(db, lead.id, LeadStatus.CRM_LIVRE)

        # Buscar slots disponíveis
        update_lead_status(db, lead.id, LeadStatus.BUSCANDO_HORARIO)
        slots = await get_available_slots()
        if not slots:
            no_slots_msg = f"Deixa eu verificar a agenda do {lead.name.split()[0]}... parece que essa semana está bem cheia. Posso te enviar os horários da próxima semana?"
            await _send_via_channel(lead, no_slots_msg)
            save_message(db, lead.id, lead.channel, "out", no_slots_msg)
            return no_slots_msg

        slot_labels = [s["label"] for s in slots[:3]]
        message = get_scheduling_message(slot_labels)

        await human_delay()
        await _send_via_channel(lead, message)
        save_message(db, lead.id, lead.channel, "out", message)

        # Salvar slots temporariamente no estado
        set_agent_state(db, f"slots_lead_{lead.id}", slots[:3])

        return message

    except Exception as e:
        logger.error(f"Erro no fluxo de agendamento para lead {lead.id}: {e}")
        fallback = f"Oi! Deixa eu checar a agenda do Guilherme e já te mando os horários disponíveis, ok? 😊"
        await _send_via_channel(lead, fallback)
        return fallback


async def confirm_appointment(lead: Lead, chosen_slot_index: int) -> bool:
    """Confirma o agendamento após lead escolher horário."""
    from calendar.google_cal import create_calendar_event
    from notifications.notifier import notify_meeting_scheduled

    db = SessionLocal()
    try:
        slots = get_agent_state(db, f"slots_lead_{lead.id}", [])
        if not slots or chosen_slot_index >= len(slots):
            logger.error(f"Slot inválido para lead {lead.id}")
            return False

        slot = slots[chosen_slot_index]
        event_id = await create_calendar_event(lead, slot["start"], slot["end"])

        db.query(Lead).filter(Lead.id == lead.id).update({
            "meeting_datetime": slot["start"],
            "calendar_event_id": event_id,
        })
        db.commit()
        update_lead_status(db, lead.id, LeadStatus.REUNIAO_AGENDADA)

        contact_method = "WhatsApp" if lead.phone else "e-mail"
        confirmation = get_confirmation_message(slot["label"], contact_method)

        await human_delay()
        await _send_via_channel(lead, confirmation)
        save_message(db, lead.id, lead.channel, "out", confirmation)

        await notify_meeting_scheduled(lead, slot["label"])

        logger.info(f"Reunião agendada: {lead.name} — {slot['label']}")
        return True

    finally:
        db.close()
