"""
Dashboard web (FastAPI) para monitoramento do agente comercial W1.
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger
from sqlalchemy.orm import Session

from config.settings import PORT
from core.memory import (
    Channel,
    Lead,
    LeadStatus,
    Message,
    SessionLocal,
    get_agent_state,
    get_daily_count,
    init_db,
    set_agent_state,
    update_lead_status,
)

app = FastAPI(title="Agente Comercial W1 — Dashboard", version="1.0.0")

init_db()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


# ── Métricas / Funil ──────────────────────────────────────────────────────────

@app.get("/api/metrics")
async def get_metrics(db: Session = Depends(get_db)):
    total = db.query(Lead).count()
    by_status = {}
    for status in LeadStatus:
        count = db.query(Lead).filter(Lead.status == status).count()
        if count > 0:
            by_status[status.value] = count

    # Funil principal
    funnel = {
        "prospectados": db.query(Lead).filter(Lead.status != LeadStatus.ARQUIVADO).count(),
        "abordados": db.query(Lead).filter(
            Lead.status.in_([
                LeadStatus.ABORDADO, LeadStatus.SEM_RESPOSTA,
                LeadStatus.FOLLOW_UP_1, LeadStatus.FOLLOW_UP_2, LeadStatus.FOLLOW_UP_3,
            ])
        ).count(),
        "responderam": db.query(Lead).filter(
            Lead.status.in_([
                LeadStatus.RESPONDEU_POSITIVO, LeadStatus.QUALIFICADO,
                LeadStatus.CRM_LIVRE, LeadStatus.CRM_BLOQUEADO,
                LeadStatus.AGUARDANDO_GUILHERME, LeadStatus.BUSCANDO_HORARIO,
            ])
        ).count(),
        "reunioes_agendadas": db.query(Lead).filter(
            Lead.status.in_([LeadStatus.REUNIAO_AGENDADA, LeadStatus.CONCLUIDO])
        ).count(),
    }

    by_channel = {}
    for channel in Channel:
        count = db.query(Lead).filter(Lead.channel == channel).count()
        if count > 0:
            by_channel[channel.value] = count

    # Métricas de hoje
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    messages_today = db.query(Message).filter(Message.created_at >= today_start).count()

    # Taxa de resposta
    approached = db.query(Lead).filter(
        Lead.status != LeadStatus.NOVO
    ).count()
    responded = db.query(Lead).filter(
        Lead.status.notin_([
            LeadStatus.NOVO, LeadStatus.ABORDADO, LeadStatus.SEM_RESPOSTA,
            LeadStatus.FOLLOW_UP_1, LeadStatus.FOLLOW_UP_2, LeadStatus.FOLLOW_UP_3,
            LeadStatus.ARQUIVADO,
        ])
    ).count()

    response_rate = round((responded / approached * 100), 1) if approached > 0 else 0
    conversion_rate = round((funnel["reunioes_agendadas"] / approached * 100), 1) if approached > 0 else 0

    agent_paused = get_agent_state(db, "agent_paused", False)

    return {
        "total_leads": total,
        "by_status": by_status,
        "funnel": funnel,
        "by_channel": by_channel,
        "messages_today": messages_today,
        "response_rate": response_rate,
        "conversion_rate": conversion_rate,
        "agent_paused": bool(agent_paused),
        "crm_blocked": by_status.get(LeadStatus.CRM_BLOQUEADO.value, 0),
    }


# ── Leads ─────────────────────────────────────────────────────────────────────

@app.get("/api/leads")
async def get_leads(
    status: Optional[str] = None,
    channel: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    query = db.query(Lead)
    if status:
        try:
            query = query.filter(Lead.status == LeadStatus(status))
        except ValueError:
            raise HTTPException(400, f"Status inválido: {status}")
    if channel:
        try:
            query = query.filter(Lead.channel == Channel(channel))
        except ValueError:
            raise HTTPException(400, f"Canal inválido: {channel}")

    total = query.count()
    leads = query.order_by(Lead.updated_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "leads": [_serialize_lead(l) for l in leads],
    }


@app.get("/api/leads/{lead_id}")
async def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    messages = (
        db.query(Message)
        .filter(Message.lead_id == lead_id)
        .order_by(Message.created_at.asc())
        .all()
    )
    return {
        **_serialize_lead(lead),
        "messages": [_serialize_message(m) for m in messages],
    }


@app.post("/api/leads/{lead_id}/release")
async def release_lead(lead_id: int, db: Session = Depends(get_db)):
    """Libera lead bloqueado no W1nner para o Guilherme dar continuidade."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    if lead.status not in (LeadStatus.CRM_BLOQUEADO, LeadStatus.AGUARDANDO_GUILHERME):
        raise HTTPException(400, "Lead não está bloqueado")

    update_lead_status(db, lead_id, LeadStatus.CRM_LIVRE)
    logger.info(f"Lead {lead_id} liberado pelo Guilherme via dashboard")
    return {"success": True, "new_status": LeadStatus.CRM_LIVRE.value}


@app.post("/api/leads/{lead_id}/archive")
async def archive_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    update_lead_status(db, lead_id, LeadStatus.ARQUIVADO)
    return {"success": True}


@app.post("/api/leads/{lead_id}/opt-out")
async def opt_out_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead não encontrado")
    db.query(Lead).filter(Lead.id == lead_id).update({"opt_out": True})
    db.commit()
    update_lead_status(db, lead_id, LeadStatus.OPT_OUT)
    return {"success": True}


# ── Controle do agente ─────────────────────────────────────────────────────────

@app.post("/api/agent/pause")
async def pause_agent(db: Session = Depends(get_db)):
    set_agent_state(db, "agent_paused", True)
    logger.info("Agente pausado via dashboard")
    try:
        from notifications.notifier import notify_agent_status
        await notify_agent_status(paused=True)
    except Exception:
        pass
    return {"success": True, "paused": True}


@app.post("/api/agent/resume")
async def resume_agent(db: Session = Depends(get_db)):
    set_agent_state(db, "agent_paused", False)
    logger.info("Agente retomado via dashboard")
    try:
        from notifications.notifier import notify_agent_status
        await notify_agent_status(paused=False)
    except Exception:
        pass
    return {"success": True, "paused": False}


# ── Webhook WhatsApp ──────────────────────────────────────────────────────────

@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    try:
        payload = await request.json()
        from channels.whatsapp import parse_incoming_webhook
        parsed = parse_incoming_webhook(payload)
        if not parsed:
            return {"status": "ignored"}

        await _process_incoming_message(
            phone=parsed["phone"],
            name=parsed["name"],
            message=parsed["message"],
            channel=Channel.WHATSAPP,
            db=db,
        )
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Erro no webhook WhatsApp: {e}")
        return {"status": "error"}


async def _process_incoming_message(
    phone: str,
    name: str,
    message: str,
    channel: Channel,
    db: Session,
):
    from core.memory import upsert_lead

    lead, _ = upsert_lead(
        db=db,
        name=name,
        channel=channel,
        channel_id=phone,
        phone=phone if channel == Channel.WHATSAPP else None,
    )

    from core.agent import handle_incoming_message
    await handle_incoming_message(lead=lead, message=message, channel=channel)


# ── Dashboard HTML ────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return HTMLResponse(_get_dashboard_html())


def _get_dashboard_html() -> str:
    return """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Agente Comercial W1 — Dashboard</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #0a0a0a; color: #e0e0e0; }
    header { background: #1a1a2e; padding: 20px 32px; border-bottom: 1px solid #2d2d4e;
             display: flex; align-items: center; justify-content: space-between; }
    header h1 { font-size: 1.4rem; color: #7c83fd; font-weight: 700; }
    header .status-badge { padding: 6px 14px; border-radius: 20px; font-size: 0.8rem;
                           font-weight: 600; cursor: pointer; border: none; }
    .badge-running { background: #1a4a1a; color: #4caf50; }
    .badge-paused  { background: #4a1a1a; color: #f44336; }
    .container { max-width: 1400px; margin: 0 auto; padding: 24px 32px; }
    .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 24px; }
    .card { background: #1a1a2e; border-radius: 12px; padding: 20px;
            border: 1px solid #2d2d4e; }
    .card h3 { font-size: 0.75rem; color: #888; text-transform: uppercase;
               letter-spacing: 1px; margin-bottom: 8px; }
    .card .value { font-size: 2rem; font-weight: 700; color: #7c83fd; }
    .card .sub { font-size: 0.8rem; color: #666; margin-top: 4px; }
    .funnel { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0;
              background: #1a1a2e; border-radius: 12px; border: 1px solid #2d2d4e;
              margin-bottom: 24px; overflow: hidden; }
    .funnel-step { padding: 20px; text-align: center; border-right: 1px solid #2d2d4e;
                   position: relative; }
    .funnel-step:last-child { border-right: none; }
    .funnel-step h4 { font-size: 0.75rem; color: #888; text-transform: uppercase;
                      letter-spacing: 1px; margin-bottom: 8px; }
    .funnel-step .n { font-size: 1.8rem; font-weight: 700; }
    .f1 .n { color: #4fc3f7; } .f2 .n { color: #aed581; }
    .f3 .n { color: #ffb74d; } .f4 .n { color: #e91e63; }
    .leads-table { background: #1a1a2e; border-radius: 12px; border: 1px solid #2d2d4e; }
    .leads-table h2 { padding: 16px 20px; font-size: 1rem; border-bottom: 1px solid #2d2d4e; }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 12px 16px; text-align: left; border-bottom: 1px solid #1e1e30; }
    th { font-size: 0.75rem; color: #888; text-transform: uppercase; }
    td { font-size: 0.85rem; }
    .pill { padding: 3px 10px; border-radius: 12px; font-size: 0.75rem; font-weight: 600; }
    .pill-novo { background:#1a2a3a; color:#4fc3f7; }
    .pill-abordado { background:#1a3a1a; color:#aed581; }
    .pill-respondeu { background:#2a2a1a; color:#ffb74d; }
    .pill-agendado { background:#2a1a2a; color:#e91e63; }
    .pill-bloqueado { background:#3a1a1a; color:#f44336; }
    .pill-arquivado { background:#1a1a1a; color:#555; }
    .action-btn { padding: 4px 10px; border-radius: 6px; font-size: 0.75rem;
                  cursor: pointer; border: 1px solid #2d2d4e; background: transparent;
                  color: #7c83fd; margin-right: 4px; }
    .action-btn:hover { background: #2d2d4e; }
    .refresh-btn { background: #7c83fd; color: #fff; border: none; padding: 8px 16px;
                   border-radius: 8px; cursor: pointer; font-size: 0.85rem; }
    .top-bar { display: flex; justify-content: space-between; align-items: center;
               margin-bottom: 16px; }
    .filter-bar { display: flex; gap: 8px; }
    select { background: #1a1a2e; border: 1px solid #2d2d4e; color: #e0e0e0;
             padding: 6px 12px; border-radius: 6px; font-size: 0.85rem; }
    .blocked-alert { background: #3a1a1a; border: 1px solid #f44336;
                     border-radius: 8px; padding: 12px 16px; margin-bottom: 16px;
                     font-size: 0.85rem; color: #f44336; }
  </style>
</head>
<body>
<header>
  <h1>🤖 Agente Comercial W1</h1>
  <button id="agentToggle" class="status-badge badge-running" onclick="toggleAgent()">
    ▶ Agente Ativo
  </button>
</header>
<div class="container">

  <div id="blockedAlert" class="blocked-alert" style="display:none"></div>

  <div class="grid-4" id="metricsGrid">
    <div class="card"><h3>Total de Leads</h3><div class="value" id="totalLeads">—</div></div>
    <div class="card"><h3>Reuniões Agendadas</h3><div class="value" id="meetings">—</div></div>
    <div class="card"><h3>Taxa de Resposta</h3><div class="value" id="responseRate">—</div></div>
    <div class="card"><h3>Mensagens Hoje</h3><div class="value" id="msgsToday">—</div></div>
  </div>

  <div class="funnel" id="funnel">
    <div class="funnel-step f1"><h4>Prospectados</h4><div class="n" id="f1">—</div></div>
    <div class="funnel-step f2"><h4>Abordados</h4><div class="n" id="f2">—</div></div>
    <div class="funnel-step f3"><h4>Responderam</h4><div class="n" id="f3">—</div></div>
    <div class="funnel-step f4"><h4>Reuniões</h4><div class="n" id="f4">—</div></div>
  </div>

  <div class="top-bar">
    <div class="filter-bar">
      <select id="filterStatus" onchange="loadLeads()">
        <option value="">Todos os status</option>
        <option value="NOVO">Novo</option>
        <option value="ABORDADO">Abordado</option>
        <option value="RESPONDEU_POSITIVO">Respondeu</option>
        <option value="REUNIAO_AGENDADA">Agendado</option>
        <option value="CRM_BLOQUEADO">Bloqueado W1nner</option>
        <option value="ARQUIVADO">Arquivado</option>
      </select>
      <select id="filterChannel" onchange="loadLeads()">
        <option value="">Todos os canais</option>
        <option value="whatsapp">WhatsApp</option>
        <option value="instagram">Instagram</option>
        <option value="linkedin">LinkedIn</option>
        <option value="email">E-mail</option>
      </select>
    </div>
    <button class="refresh-btn" onclick="loadAll()">↻ Atualizar</button>
  </div>

  <div class="leads-table">
    <h2>Leads Ativos</h2>
    <table>
      <thead>
        <tr>
          <th>Nome</th><th>Canal</th><th>Status</th><th>Score</th>
          <th>Último Contato</th><th>Ações</th>
        </tr>
      </thead>
      <tbody id="leadsBody"></tbody>
    </table>
  </div>
</div>

<script>
async function loadAll() {
  await Promise.all([loadMetrics(), loadLeads()]);
}

async function loadMetrics() {
  const r = await fetch('/api/metrics');
  const d = await r.json();
  document.getElementById('totalLeads').textContent = d.total_leads;
  document.getElementById('meetings').textContent = d.funnel.reunioes_agendadas;
  document.getElementById('responseRate').textContent = d.response_rate + '%';
  document.getElementById('msgsToday').textContent = d.messages_today;
  document.getElementById('f1').textContent = d.funnel.prospectados;
  document.getElementById('f2').textContent = d.funnel.abordados;
  document.getElementById('f3').textContent = d.funnel.responderam;
  document.getElementById('f4').textContent = d.funnel.reunioes_agendadas;

  const btn = document.getElementById('agentToggle');
  if (d.agent_paused) {
    btn.textContent = '⏸ Agente Pausado'; btn.className = 'status-badge badge-paused';
  } else {
    btn.textContent = '▶ Agente Ativo'; btn.className = 'status-badge badge-running';
  }

  const alert = document.getElementById('blockedAlert');
  if (d.crm_blocked > 0) {
    alert.style.display = 'block';
    alert.textContent = `⚠️ ${d.crm_blocked} lead(s) bloqueado(s) no W1nner aguardando sua decisão.`;
  } else {
    alert.style.display = 'none';
  }
}

async function loadLeads() {
  const status = document.getElementById('filterStatus').value;
  const channel = document.getElementById('filterChannel').value;
  let url = '/api/leads?limit=50';
  if (status) url += '&status=' + status;
  if (channel) url += '&channel=' + channel;
  const r = await fetch(url);
  const d = await r.json();
  const tbody = document.getElementById('leadsBody');
  tbody.innerHTML = d.leads.map(l => `
    <tr>
      <td><strong>${l.name}</strong>${l.profession ? '<br><small style="color:#888">'+l.profession+'</small>' : ''}</td>
      <td>${l.channel}</td>
      <td><span class="pill ${pillClass(l.status)}">${l.status}</span></td>
      <td>${l.score}</td>
      <td style="color:#888;font-size:0.8rem">${formatDate(l.last_message_at)}</td>
      <td>
        ${l.status === 'CRM_BLOQUEADO' ? '<button class="action-btn" onclick="releaseLead('+l.id+')">Liberar</button>' : ''}
        <button class="action-btn" onclick="archiveLead('+l.id+')">Arquivar</button>
        <button class="action-btn" onclick="viewLead('+l.id+')">Ver</button>
      </td>
    </tr>
  `).join('');
}

function pillClass(status) {
  if (['NOVO'].includes(status)) return 'pill-novo';
  if (['ABORDADO','SEM_RESPOSTA','FOLLOW_UP_1','FOLLOW_UP_2','FOLLOW_UP_3'].includes(status)) return 'pill-abordado';
  if (['RESPONDEU_POSITIVO','QUALIFICADO','CRM_LIVRE','BUSCANDO_HORARIO'].includes(status)) return 'pill-respondeu';
  if (['REUNIAO_AGENDADA','CONCLUIDO'].includes(status)) return 'pill-agendado';
  if (['CRM_BLOQUEADO','AGUARDANDO_GUILHERME'].includes(status)) return 'pill-bloqueado';
  return 'pill-arquivado';
}

function formatDate(dt) {
  if (!dt) return '—';
  return new Date(dt).toLocaleString('pt-BR', {day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
}

async function toggleAgent() {
  const r = await fetch('/api/metrics');
  const d = await r.json();
  const endpoint = d.agent_paused ? '/api/agent/resume' : '/api/agent/pause';
  await fetch(endpoint, {method:'POST'});
  loadMetrics();
}

async function releaseLead(id) {
  await fetch('/api/leads/' + id + '/release', {method:'POST'});
  loadLeads();
}

async function archiveLead(id) {
  if (!confirm('Arquivar este lead?')) return;
  await fetch('/api/leads/' + id + '/archive', {method:'POST'});
  loadLeads();
}

function viewLead(id) {
  window.open('/api/leads/' + id, '_blank');
}

loadAll();
setInterval(loadAll, 30000);
</script>
</body>
</html>
"""


def _serialize_lead(l: Lead) -> dict:
    return {
        "id": l.id,
        "name": l.name,
        "phone": l.phone,
        "email": l.email,
        "channel": l.channel.value,
        "channel_id": l.channel_id,
        "status": l.status.value,
        "score": l.score,
        "profession": l.profession,
        "company": l.company,
        "life_moment": l.life_moment,
        "crm_blocked": l.crm_blocked,
        "crm_consultant": l.crm_consultant,
        "meeting_datetime": l.meeting_datetime.isoformat() if l.meeting_datetime else None,
        "last_message_at": l.last_message_at.isoformat() if l.last_message_at else None,
        "created_at": l.created_at.isoformat() if l.created_at else None,
        "opt_out": l.opt_out,
        "notes": l.notes,
    }


def _serialize_message(m: Message) -> dict:
    return {
        "id": m.id,
        "direction": m.direction,
        "content": m.content,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
