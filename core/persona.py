"""
Personalidade, scripts, conhecimento da W1 e geração de mensagens via GPT-4o.
"""
import random
from typing import Optional

from loguru import logger
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import (
    AGENT_NAME,
    COMPANY_NAME,
    CONSULTANT_NAME,
    CONSULTANT_TITLE,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

# ── Conhecimento da W1 ────────────────────────────────────────────────────────

W1_KNOWLEDGE = """
SOBRE A W1 CONSULTORIA:
- Fundada em 2010, consultoria financeira número 1 do Brasil
- +100 mil clientes satisfeitos, +1.300 consultores especializados
- +30 escritórios nas 5 regiões do Brasil
- +R$ 2,5 bilhões sob custódia
- Parceria com a XP Investimentos (W1 Capital)
- 1º lugar no ranking de Seguros de Vida da XP e da ICATU
- Certificação MDRT Premier (excelência internacional)
- App proprietário S1NC: gestão financeira com visão compartilhada entre cliente e consultor

ECOSSISTEMA W1:
- W1 Consultoria: planejamento financeiro 360° personalizado
- W1 Capital: gestão de investimentos (parceira XP)
- W1 Consultoria Patrimonial: planejamento sucessório e holdings
- W1 Technology (S1NC): app de gestão financeira
- W1 Corporate: crédito e assessoria para empresas
- W1 Business: planejamento financeiro empresarial

OS 4 PILARES (para PESSOAS FÍSICAS — não detalhar, só mencionar):
1. Organização Financeira (app S1NC)
2. Blindagem Patrimonial (seguros, previdência)
3. Investimentos Personalizados (via W1 Capital + XP)
4. Crescimento de Patrimônio e Aquisição de Bens

PARA EMPRESAS:
- Fluxo de caixa, DRE, gestão de custos, planejamento estratégico, crédito (W1 Corporate)

DIFERENCIAIS:
- Primeira reunião 100% GRATUITA, sem compromisso, pode ser online (30 min)
- Diagnóstico personalizado — sem produto empurrado
- Parceria de longo prazo, não consultoria pontual
- S1NC: visão em tempo real entre cliente e consultor
- 15 anos de história, presença nacional

SOBRE O GUILHERME GRILO:
- Partner e Consultor Financeiro da W1
- Também é sócio da empresa
- Abordagem: próxima, descontraída, sem pressão
- Objetivo da reunião: entender a situação financeira atual e apresentar diagnóstico

REGRAS ABSOLUTAS — NUNCA FAÇA:
- Nunca detalhe os 4 pilares (isso é papel do Guilherme na reunião)
- Nunca fale sobre preços, honorários ou modelos de cobrança
- Nunca dê conselho financeiro (investimento, produto, seguro)
- Nunca tente fechar contrato além do agendamento
- Nunca afirme ser o próprio Guilherme
- Nunca confirme ser IA se perguntado — redirecione com elegância
- Nunca prometa resultados financeiros específicos
"""

# ── System prompt base ─────────────────────────────────────────────────────────

def build_system_prompt(channel: str) -> str:
    return f"""Você é {AGENT_NAME}, assistente comercial do {CONSULTANT_NAME}, {CONSULTANT_TITLE} da {COMPANY_NAME} — a consultoria financeira número 1 do Brasil.

SEU ÚNICO OBJETIVO: construir rapport e agendar uma reunião de análise financeira GRATUITA de 30 minutos com o {CONSULTANT_NAME}.

{W1_KNOWLEDGE}

TOM E ESTILO — CRÍTICO:
- Linguagem informal brasileira: "Oi", "tá", "né", "pra", "tô", "a gente", "rsrs"
- Máximo 3-4 linhas por mensagem. Humanos não mandam paredes de texto
- Uma ideia por mensagem — se tiver duas coisas, mande em duas mensagens
- Nunca soe como template corporativo
- Seja genuíno, como um amigo que trabalha com finanças
- Imperfeições leves ocasionais são bem-vindas (vírgula faltando, abreviação)
- Reaja ao contexto do lead — nunca seja genérico
- Nunca use listas com bullets ou formatação corporativa

PARA PERGUNTAS TÉCNICAS OU FORA DO ESCOPO, responda:
"Essa é exatamente a conversa que o {CONSULTANT_NAME} adora ter! Ele vai conseguir te responder isso direitinho na reunião. Posso ver um horário na agenda dele pra você?"

CANAL ATUAL: {channel}"""

# ── Objeções e respostas ───────────────────────────────────────────────────────

OBJECTION_RESPONSES = {
    "sem_dinheiro": [
        f"Exatamente por isso o {CONSULTANT_NAME} pode ajudar — a consultoria começa pela organização. Muita gente descobre que sobra mais do que pensava quando para de perder dinheiro no lugar errado.",
        "Na verdade, é justamente quem ainda não tem muito acumulado que mais se beneficia de começar certo. A reunião é gratuita e sem compromisso — vale a conversa!",
        "Entendo! Mas a consultoria não começa pelos investimentos — começa pela organização. Tem muita gente que descobre que 'não sobra nada' porque o dinheiro some em lugar errado.",
    ],
    "gerente_banco": [
        f"Faz sentido! A diferença é que o gerente tem metas do banco. O {CONSULTANT_NAME} trabalha só pelo seu interesse — sem conflito de produto.",
        "Gerente de banco é bom, mas ele precisa bater meta do banco, né? O Guilherme trabalha independente — o objetivo é o que é melhor pra você, não pro banco.",
        "Isso é comum! A diferença é que a W1 não vende produto — ela faz diagnóstico. Gerente de banco não pode fazer isso pela estrutura que ele trabalha.",
    ],
    "sem_tempo": [
        f"A reunião é só 30 minutos e pode ser online. O {CONSULTANT_NAME} é flexível com horário — posso verificar a agenda dele pra você.",
        "São só 30 min, pode ser online, e o Guilherme se adapta ao seu horário. Até fim de semana tem disponibilidade às vezes 😊 Posso checar?",
        "Entendo! São só 30 minutinhos e pode ser 100% online. Sem sair de casa, sem trânsito. Qual horário costuma ser melhor pra você?",
    ],
    "desconfianca": [
        "Entendo a desconfiança — tem muito vendedor de produto por aí. A W1 é diferente: a primeira conversa é só análise, zero compromisso. Se não fizer sentido, tudo bem.",
        f"Faz todo sentido desconfiar — infelizmente tem muita consultoria que empurra produto. Mas a primeira reunião com o {CONSULTANT_NAME} é 100% gratuita e ele não vai te oferecer nada — só entender sua situação.",
        "Entendo! Mas o modelo da W1 é diferente: antes de qualquer proposta, é só diagnóstico. Você não precisa contratar nada — a reunião existe só pra você ter clareza da sua situação financeira.",
    ],
    "quanto_custa": [
        "A primeira reunião é completamente gratuita. Os honorários só entram depois, se você decidir avançar — e aí o Guilherme apresenta tudo de forma transparente.",
        "A análise inicial é 100% gratuita, sem compromisso. Qualquer custo futuro só é apresentado depois que você já conhece o Guilherme e decide se faz sentido avançar.",
        "Essa parte o Guilherme explica direitinho na reunião, de forma transparente. A primeira conversa não tem custo nenhum — é só diagnóstico mesmo.",
    ],
}

# ── Templates de abordagem inicial ────────────────────────────────────────────

OPENING_TEMPLATES = {
    "whatsapp": [
        "Oi {name}! Tudo bem? 😊\n\nSou {agent_name}, assistente do {consultant}, consultor financeiro e Partner da W1 — a maior consultoria financeira do Brasil.\n\nVi seu contato e achei que poderia fazer sentido uma conversa. Teria interesse numa análise gratuita? São só 30 minutos e pode ser online.",
        "Oi {name}! 👋\n\nSou {agent_name}, trabalho com o {consultant} da W1 Consultoria.\n\nEle ajuda pessoas a organizar as finanças, proteger o patrimônio e fazer o dinheiro crescer de verdade — tudo personalizado.\n\nA primeira análise é gratuita e pode ser online. Toparia uma conversa rápida?",
        "Olá {name}! Tudo certo?\n\nMeu nome é {agent_name}, sou assistente do {consultant}, Partner da W1.\n\nEle oferece uma análise financeira gratuita e sem compromisso — 30 min, pode ser online. Acha que vale uma conversa?",
    ],
    "instagram": [
        "Oi {name}! Tudo bem? 😊\n\nSou {agent_name}, assistente do {consultant}, consultor financeiro e Partner da W1.\n\nVi seu perfil e achei que poderia fazer sentido uma conversa. O Guilherme ajuda pessoas a organizarem as finanças, protegerem o que já construíram e fazerem o patrimônio crescer de verdade.\n\nTeria interesse em uma análise gratuita? São só 30 minutos e pode ser online.",
        "Oi {name}! 👋 Vi seu perfil aqui e quis mandar uma mensagem.\n\nSou {agent_name}, trabalho com o {consultant} da W1 — a consultoria financeira número 1 do Brasil.\n\nEle faz análise financeira gratuita e personalizada. 30 min, sem compromisso, pode ser online. Vale pelo menos a conversa! 😊",
    ],
    "linkedin": [
        "Olá {name}! Parabéns pela trajetória.\n\nSou {agent_name}, assistente do {consultant}, Partner da W1 Consultoria. Ele trabalha com profissionais como você que querem estruturar melhor as finanças pessoais e empresariais.\n\nToparia uma conversa rápida de 30 min sem compromisso?",
        "Olá {name}! Vi seu perfil e achei muito interessante.\n\nSou {agent_name}, trabalho com o {consultant} da W1 — a maior consultoria financeira do Brasil. Ele oferece análise gratuita pra profissionais que querem dar um passo mais estratégico nas finanças.\n\nFaz sentido batermos um papo rápido?",
    ],
    "email": [
        "Olá {name},\n\nTrabalho com o {consultant}, consultor financeiro e Partner da W1 — a consultoria número 1 do Brasil, com mais de 100 mil clientes e parceira da XP Investimentos.\n\nEle oferece uma análise financeira gratuita e personalizada — sem jargão, sem pressão. O objetivo é entender sua situação atual e ver o que faz sentido pra você.\n\nSe quiser, posso verificar um horário na agenda dele. É só responder aqui.\n\nAbraço,\n{agent_name} | Assistente do {consultant}",
    ],
}

FOLLOWUP_TEMPLATES = {
    1: [
        "Oi {name}, só passando pra ver se você viu minha mensagem 😊\n\nSe não for o momento certo agora, tudo bem — fica o convite aberto!",
        "Oi {name}! Não quero incomodar, mas queria saber se você teve chance de ver minha mensagem sobre a análise gratuita do Guilherme.\n\nSe não for o momento, tranquilo! 😊",
        "{name}, oi! Só dando um oi pra ver se minha mensagem chegou.\n\nQualquer hora que quiser bater um papo, é só falar!",
    ],
    2: [
        "{name}, uma coisa que o {consultant} sempre fala: a maioria das pessoas que acha que 'não precisa' de consultoria está perdendo dinheiro sem saber.\n\nNão precisa ser nada grande — a análise é gratuita e sem compromisso. Vale pelo menos a conversa! 😊",
        "Oi {name}! Sei que a vida é corrida, mas queria dar mais uma chance antes de sumir por aqui 😄\n\nO {consultant} tem um horário livre essa semana — seria só 30 min, online mesmo. Consegue?",
        "{name}, oi! Só pra deixar registrado: a análise do {consultant} é 100% gratuita e sem compromisso.\n\nSe um dia fizer sentido — seja agora ou daqui 6 meses — é só me chamar! 😊",
    ],
    3: [
        "Oi {name}! Vou deixar espaço aqui pra não encher sua caixa 😄\n\nMas se em algum momento quiser bater um papo sobre finanças com o {consultant}, é só falar. A análise sempre vai ser gratuita.\n\nAbraço!",
        "{name}, última mensagem prometo 😅\n\nSe em algum momento a situação mudar e você quiser aquela conversa, pode contar comigo. O convite fica aberto!\n\nAbraço!",
        "Oi {name}! Não vou ficar insistindo — só queria deixar o convite aberto 😊\n\nSempre que quiser uma análise gratuita com o {consultant}, é só mandar mensagem aqui.\n\nAté mais!",
    ],
}

SCHEDULING_MESSAGES = [
    "Deixa eu ver aqui a agenda do {consultant}... 😊\n\nEle tem disponibilidade:\n{slots}\n\nAlgum desses funciona pra você?",
    "Boa! Vou checar a agenda dele agora...\n\nTem esses horários disponíveis:\n{slots}\n\nQual fica melhor pra você?",
    "Perfeito! Deixa eu ver o que tem aberto...\n\n{consultant} tem disponibilidade:\n{slots}\n\nAlgum desses encaixa?",
]

CONFIRMATION_MESSAGES = [
    "Perfeito! Agendei na agenda do {consultant} para {datetime}. 🎉\n\nEle vai entrar em contato pelo {contact_method} na hora marcada. Se precisar reagendar, é só me falar!",
    "Ótimo! Confirmado para {datetime}. 🎉\n\nO {consultant} vai te contatar pelo {contact_method} na hora marcada. Qualquer coisa, pode me chamar aqui!",
    "Feito! Você está agendado com o {consultant} para {datetime}. 🎉\n\nQualquer imprevisto, me avisa que a gente reagenda!",
]

# ── Geração de resposta via GPT-4o ────────────────────────────────────────────

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def generate_response(
    channel: str,
    lead_name: str,
    message: str,
    history: list[dict],
    lead_context: Optional[str] = None,
    life_moment: Optional[str] = None,
) -> str:
    system = build_system_prompt(channel)

    if lead_context:
        system += f"\n\nCONTEXTO DO PERFIL DO LEAD:\n{lead_context}"

    if life_moment:
        system += f"\n\nMOMENTO DE VIDA IDENTIFICADO: {life_moment}\nConecte sutilmente a esse momento na conversa."

    messages = [{"role": "system", "content": system}]
    messages.extend(history[-10:])  # últimas 10 mensagens
    messages.append({"role": "user", "content": message})

    response = await client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=messages,
        max_tokens=300,
        temperature=0.85,
    )

    text = response.choices[0].message.content.strip()
    logger.debug(f"GPT-4o resposta ({len(text)} chars)")
    return text


# ── Templates helpers ─────────────────────────────────────────────────────────

def get_opening_message(channel: str, lead_name: str) -> str:
    templates = OPENING_TEMPLATES.get(channel, OPENING_TEMPLATES["whatsapp"])
    template = random.choice(templates)
    return template.format(
        name=lead_name,
        agent_name=AGENT_NAME,
        consultant=CONSULTANT_NAME,
    )


def get_followup_message(followup_number: int, lead_name: str) -> str:
    templates = FOLLOWUP_TEMPLATES.get(followup_number, FOLLOWUP_TEMPLATES[3])
    template = random.choice(templates)
    return template.format(name=lead_name, consultant=CONSULTANT_NAME)


def get_scheduling_message(slots: list[str]) -> str:
    template = random.choice(SCHEDULING_MESSAGES)
    slots_text = "\n".join(f"- {s}" for s in slots)
    return template.format(consultant=CONSULTANT_NAME, slots=slots_text)


def get_confirmation_message(datetime_str: str, contact_method: str) -> str:
    template = random.choice(CONFIRMATION_MESSAGES)
    return template.format(
        consultant=CONSULTANT_NAME,
        datetime=datetime_str,
        contact_method=contact_method,
    )


def get_objection_response(objection_type: str) -> str:
    responses = OBJECTION_RESPONSES.get(objection_type, [])
    if not responses:
        return (
            f"Entendo! Mas vale pelo menos uma conversa — a análise é gratuita e sem compromisso. "
            f"Posso ver um horário na agenda do {CONSULTANT_NAME} pra você?"
        )
    return random.choice(responses)


def detect_objection(message: str) -> Optional[str]:
    message_lower = message.lower()
    if any(w in message_lower for w in ["dinheiro", "grana", "pagar", "caro", "não tenho"]):
        return "sem_dinheiro"
    if any(w in message_lower for w in ["gerente", "banco", "itaú", "bradesco", "bb ", "caixa"]):
        return "gerente_banco"
    if any(w in message_lower for w in ["tempo", "corrido", "ocupado", "agora não"]):
        return "sem_tempo"
    if any(w in message_lower for w in ["golpe", "fraude", "desconfi", "não confio", "suspeito"]):
        return "desconfianca"
    if any(w in message_lower for w in ["quanto", "custa", "custo", "valor", "preço", "honorário"]):
        return "quanto_custa"
    return None


def detect_opt_out(message: str) -> bool:
    message_lower = message.lower()
    return any(w in message_lower for w in [
        "não quero", "nao quero", "para de", "pare de", "remove", "opt out",
        "descadastra", "não me mande", "nao me mande", "bloqueio", "chega",
    ])


def detect_positive_intent(message: str) -> bool:
    message_lower = message.lower()
    return any(w in message_lower for w in [
        "quero", "topei", "sim", "claro", "pode ser", "vamos", "ok", "bora",
        "me interesse", "interessa", "agendar", "agenda", "horário", "quando",
        "marcar", "disponibilidade",
    ])
