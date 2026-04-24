#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  run.sh – One-click setup & launch for Smart Document Analyzer
#  Usage:  chmod +x scripts/run.sh && ./scripts/run.sh
#  Or:     ./scripts/run.sh --docker     (launch via Docker Compose)
#          ./scripts/run.sh --reset      (wipe data + restart fresh)
#          ./scripts/run.sh --check      (check deps without launching)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

# ── Colours ──────────────────────────────────────────────────────────────────
BOLD='\033[1m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
log()  { echo -e "${GREEN}[✓]${NC} $*"; }
warn() { echo -e "${YELLOW}[!]${NC} $*"; }
err()  { echo -e "${RED}[✗]${NC} $*"; exit 1; }
info() { echo -e "${CYAN}[i]${NC} $*"; }

# ── Parse flags ───────────────────────────────────────────────────────────────
USE_DOCKER=false; RESET=false; CHECK_ONLY=false; PORT=8501
for arg in "$@"; do
  case $arg in
    --docker) USE_DOCKER=true ;;
    --reset)  RESET=true ;;
    --check)  CHECK_ONLY=true ;;
    --port=*) PORT="${arg#*=}" ;;
  esac
done

echo -e "\n${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}  📄  Smart Document Analyzer  ${NC}"
echo -e "${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}\n"

# ── Docker mode ───────────────────────────────────────────────────────────────
if $USE_DOCKER; then
  command -v docker &>/dev/null || err "Docker not found. Install Docker Desktop."
  [ -f ".env" ] || { cp .env.template .env; warn "Created .env – please add your API keys."; }
  info "Building and starting containers…"
  docker compose up --build -d
  log "App running at: http://localhost:${PORT}"
  exit 0
fi

# ── Reset mode ────────────────────────────────────────────────────────────────
if $RESET; then
  warn "Resetting all data (uploads, vectorstore, logs)…"
  read -p "  Are you sure? [y/N] " confirm
  [[ "${confirm,,}" == "y" ]] || { info "Aborted."; exit 0; }
  rm -rf data/uploads/* data/processed/* data/vectorstore/* logs/*
  log "Data cleared."
fi

# ── Python check ──────────────────────────────────────────────────────────────
PYTHON=""
for cmd in python3.11 python3.12 python3.10 python3; do
  if command -v "$cmd" &>/dev/null; then
    ver=$($cmd -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    major=${ver%%.*}; minor=${ver##*.}
    if [[ $major -ge 3 && $minor -ge 10 ]]; then
      PYTHON="$cmd"; break
    fi
  fi
done
[[ -n "$PYTHON" ]] || err "Python 3.10+ not found. Install from https://python.org"
log "Python: $($PYTHON --version) → $PYTHON"

# ── System dependency checks ──────────────────────────────────────────────────
info "Checking system dependencies…"
MISSING_SYS=()
command -v tesseract &>/dev/null && log "Tesseract OCR: found" || { MISSING_SYS+=("tesseract-ocr"); warn "Tesseract not found (OCR disabled for scanned PDFs)"; }
command -v gs         &>/dev/null && log "Ghostscript:   found" || warn "Ghostscript not found (optional)"
command -v pdfinfo    &>/dev/null && log "Poppler:       found" || { MISSING_SYS+=("poppler-utils"); warn "Poppler not found (some PDF features may be limited)"; }

if [[ ${#MISSING_SYS[@]} -gt 0 ]]; then
  warn "To install missing system deps on Ubuntu/Debian:"
  warn "  sudo apt-get install ${MISSING_SYS[*]}"
  warn "On macOS: brew install ${MISSING_SYS[*]}"
fi

$CHECK_ONLY && { echo ""; info "Check complete."; exit 0; }

# ── Virtual environment ───────────────────────────────────────────────────────
if [ ! -d ".venv" ]; then
  info "Creating virtual environment…"
  $PYTHON -m venv .venv
  log "Virtual environment created at .venv"
fi
source .venv/bin/activate
log "Virtual environment activated"

# ── Install / upgrade deps ────────────────────────────────────────────────────
STAMP=".venv/.last_install"
REQ_HASH=$(md5sum requirements.txt 2>/dev/null | cut -d' ' -f1 || md5 -q requirements.txt 2>/dev/null || echo "")
CACHED_HASH=$(cat "$STAMP" 2>/dev/null || echo "")

if [[ "$REQ_HASH" != "$CACHED_HASH" ]]; then
  info "Installing / updating dependencies…"
  pip install --quiet --upgrade pip
  pip install --quiet -r requirements.txt
  echo "$REQ_HASH" > "$STAMP"
  log "Dependencies installed"
else
  log "Dependencies up to date (use 'pip install -r requirements.txt' to force)"
fi

# ── .env setup ────────────────────────────────────────────────────────────────
if [ ! -f ".env" ]; then
  cp .env.template .env
  warn ".env created from template – please add your API keys:"
  warn "  nano .env   (or open in any text editor)"
fi

# Check for at least one LLM key
if grep -qE "^(GROQ|OPENAI)_API_KEY=your_" .env 2>/dev/null; then
  warn "No API key configured in .env"
  warn "  For free Groq access: https://console.groq.com"
  warn "  Set GROQ_API_KEY in .env before using the chat feature."
fi

# ── Data dirs ─────────────────────────────────────────────────────────────────
mkdir -p data/uploads data/processed data/vectorstore logs
log "Data directories ready"

# ── Launch ────────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
log "Launching Smart Document Analyzer"
echo -e "  ${BOLD}→ http://localhost:${PORT}${NC}"
echo -e "${BOLD}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}\n"

streamlit run app.py \
  --server.port "$PORT" \
  --server.headless false \
  --browser.gatherUsageStats false \
  --theme.base dark
