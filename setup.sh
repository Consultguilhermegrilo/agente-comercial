#!/usr/bin/env bash
# =============================================================================
# setup.sh — Instalação e inicialização do Agente Comercial W1
# =============================================================================
set -e

PYTHON=${PYTHON:-python3.11}
VENV_DIR=".venv"

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║       Agente Comercial W1 — Setup Inicial                ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""

# ── Verificar Python 3.11+ ────────────────────────────────────────────────────
PYTHON_VERSION=$($PYTHON -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
REQUIRED="3.11"
if ! $PYTHON -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"; then
    echo "❌ Python $REQUIRED+ necessário. Versão atual: $PYTHON_VERSION"
    exit 1
fi
echo "✅ Python $PYTHON_VERSION detectado"

# ── Criar virtualenv ──────────────────────────────────────────────────────────
if [ ! -d "$VENV_DIR" ]; then
    echo "📦 Criando ambiente virtual..."
    $PYTHON -m venv $VENV_DIR
fi

source $VENV_DIR/bin/activate
echo "✅ Ambiente virtual ativado"

# ── Instalar dependências ─────────────────────────────────────────────────────
echo "📦 Instalando dependências Python..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo "✅ Dependências instaladas"

# ── Instalar Playwright + browser ─────────────────────────────────────────────
echo "🌐 Instalando Playwright e Chromium..."
playwright install chromium
playwright install-deps chromium
echo "✅ Playwright pronto"

# ── Criar .env a partir do exemplo ───────────────────────────────────────────
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "📝 .env criado a partir do .env.example"
    echo "   ⚠️  Preencha o .env com suas credenciais antes de continuar!"
else
    echo "✅ .env já existe"
fi

# ── Inicializar banco de dados ────────────────────────────────────────────────
echo "🗄️  Inicializando banco de dados..."
$PYTHON -c "
from config.settings import DATABASE_URL
from core.memory import init_db
init_db()
print('Banco inicializado com sucesso')
"
echo "✅ Banco de dados pronto"

# ── Criar diretórios de sessão ────────────────────────────────────────────────
mkdir -p sessions logs
echo "✅ Diretórios criados"

echo ""
echo "╔══════════════════════════════════════════════════════════╗"
echo "║  Setup concluído! Próximos passos:                       ║"
echo "║                                                           ║"
echo "║  1. Edite o .env com suas credenciais                    ║"
echo "║  2. python setup_google_auth.py  (Google Calendar)       ║"
echo "║  3. python setup_sessions.py     (Instagram/LinkedIn)    ║"
echo "║  4. python main.py               (Iniciar agente)        ║"
echo "╚══════════════════════════════════════════════════════════╝"
echo ""
