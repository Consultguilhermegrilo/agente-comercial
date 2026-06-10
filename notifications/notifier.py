"""
Notificações para o Guilherme via WhatsApp principal.
"""
from datetime import datetime
from typing import Optional

from loguru import logger

from config.settings import CONSULTANT_NAME, GUILHERME_WHATSAPP


async def _send_to_guilherme(message: str) -> bool:
    if not GUILHERME_WHATSAPP:
        logger.warning("GUILHERME_WHATSAPP não configurado — notificação não enviada")
        return False
    try:
        from channels.whatsapp import send_whatsapp_message
        return await send_whatsapp_message(GUILHERME_WHATSAPP, message)
    except Exception as e:
        logger.error(f"Erro ao notificar Guilherme: {e}")
        return False


async def notify_meeting_scheduled(lead, slot_label: str) -> bool:
    """Notifica o Guilherme quando uma reunião é agendada."""
    contact = lead.phone or lead.email or "não informado"
    msg = (
        f"✅ *Nova reunião agendada!*\n\n"
        f"👤 *Cliente:* {lead.name}\n"
        f"🗓️ *Horário:* {slot_label}\n"
        f"📱 *Canal:* {lead.channel.value}\n"
        f"📞 *Contato:* {contact}\n"
    )
    if lead.profession:
        msg += f"💼 *Profissão:* {lead.profession}\n"
    if lead.life_moment:
        moment_labels = {
            "filho_recente": "acabou de ter filho",
            "casamento": "se casou recentemente",
            "imovel": "comprou imóvel",
            "promocao": "foi promovido",
            "heranca": "recebeu herança",
            "aposentadoria": "quer se aposentar",
            "empresa_aberta": "abriu empresa",
        }
        msg += f"🎯 *Momento:* {moment_labels.get(lead.life_moment, lead.life_moment)}\n"
    if lead.notes:
        msg += f"\n📝 *Contexto:*\n{lead.notes[:300]}"

    logger.info(f"Notificando Guilherme sobre reunião com {lead.name}")
    return await _send_to_guilherme(msg)


async def notify_crm_blocked(lead, crm_result: dict) -> bool:
    """Notifica o Guilherme quando um lead está bloqueado no W1nner."""
    msg = (
        f"⚠️ *Lead bloqueado no W1nner*\n\n"
        f"👤 *Nome do lead:* {lead.name}\n"
        f"📱 *Celular:* {lead.phone or 'não informado'}\n"
        f"📲 *Canal de origem:* {lead.channel.value}\n"
        f"👨‍💼 *Consultor responsável:* {crm_result.get('consultant', 'desconhecido')}\n"
        f"📞 *Contato do consultor:* {crm_result.get('consultant_phone', 'não disponível')}\n"
        f"🏆 *Líder:* {crm_result.get('leader', 'não disponível')}\n\n"
        f"⏸️ Toda interação com esse lead foi pausada.\n"
        f"Aguardando sua decisão para puxar esse lead para sua base."
    )
    logger.warning(f"Notificando Guilherme sobre lead bloqueado: {lead.name}")
    return await _send_to_guilherme(msg)


async def notify_daily_summary(stats: dict) -> bool:
    """Envia resumo diário de atividades para o Guilherme."""
    today = datetime.now().strftime("%d/%m/%Y")
    msg = (
        f"📊 *Resumo do Agente — {today}*\n\n"
        f"👥 *Novos leads prospectados:* {stats.get('new_leads', 0)}\n"
        f"📤 *Abordagens realizadas:* {stats.get('approached', 0)}\n"
        f"📬 *Follow-ups enviados:* {stats.get('followups_sent', 0)}\n"
        f"💬 *Respostas recebidas:* {stats.get('responses_received', 0)}\n"
        f"📅 *Reuniões agendadas:* {stats.get('meetings_scheduled', 0)}\n"
        f"🚫 *Leads bloqueados W1nner:* {stats.get('crm_blocked', 0)}\n\n"
    )

    channel_breakdown = stats.get("by_channel", {})
    if channel_breakdown:
        msg += "*Por canal:*\n"
        for channel, count in channel_breakdown.items():
            msg += f"  • {channel}: {count}\n"

    return await _send_to_guilherme(msg)


async def notify_error(context: str, error: str) -> bool:
    """Notifica o Guilherme sobre erros críticos do agente."""
    msg = (
        f"🔴 *Erro no Agente Comercial*\n\n"
        f"📍 *Contexto:* {context}\n"
        f"❌ *Erro:* {error[:300]}\n\n"
        f"O agente continua rodando, mas pode precisar de atenção."
    )
    logger.error(f"Notificando Guilherme sobre erro: {context} — {error[:100]}")
    return await _send_to_guilherme(msg)


async def notify_agent_status(paused: bool) -> bool:
    """Notifica mudança de status do agente (pausado/ativo)."""
    if paused:
        msg = "⏸️ *Agente Comercial pausado* via dashboard."
    else:
        msg = "▶️ *Agente Comercial retomado* via dashboard."
    return await _send_to_guilherme(msg)
