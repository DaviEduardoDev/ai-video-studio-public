#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOCAL_BIN="$HOME/.local/bin"
INSTALL_MANIM=1
INSTALL_REA_VIDEO=1
INSTALL_HYPERFRAMES=1
WITH_OLLAMA=0
OLLAMA_MODEL="qwen2.5-coder:7b"
TMP_DIR=""
STARTED_OLLAMA_PID=""

usage() {
  cat <<'EOF'
Uso: ./setup.sh [opções]

Configura o workspace completo do ai-video-studio após um git clone em máquina nova:
  - FFmpeg / FFprobe (estático em ~/.local/bin se ausente)
  - Node.js 22+ via fnm + dependências do remotion-studio (e browser Remotion)
  - Python 3.12 via uv + venv e pacotes do faceless-toolkit
  - CLIs de edição IA (aider-chat e opencode-ai) para ai-edit.sh e opencode.json
  - hyperframes-studio (GSAP + Chromium Headless Shell para cenas HTML5 → MP4, exceto com --no-hyperframes)
  - rea-video (.venv Python 3.12 + OCR + CLI rea-video + skills, exceto com --no-rea-video)
  - Micromamba + ambiente Manim em manim-studio/.conda-env (exceto com --no-manim)
  - Ollama em espaço de usuário + serviço systemd + modelos locais recomendados (qwen2.5-coder:7b ~4.7 GB, via --with-ollama)
  - Diretórios locais de trabalho, .env inicial e permissões de execução

Opções:
  --with-ollama    Instala Ollama (~/.local/ollama), configura ollama.service e baixa qwen2.5-coder:7b (~4.7 GB)
  --no-manim       Pula a instalação do micromamba / manim-studio/.conda-env
  --no-rea-video   Pula a instalação do rea-video (.venv e CLI rea-video)
  --no-hyperframes Pula a instalação do hyperframes-studio e browser headless
  -h, --help       Mostra esta ajuda
EOF
}

for arg in "$@"; do
  case "$arg" in
    --with-ollama)    WITH_OLLAMA=1 ;;
    --no-manim)       INSTALL_MANIM=0 ;;
    --no-rea-video)   INSTALL_REA_VIDEO=0 ;;
    --no-hyperframes) INSTALL_HYPERFRAMES=0 ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[erro] Opção desconhecida: $arg" >&2
      usage >&2
      exit 1
      ;;
  esac
done

cleanup() {
  if [[ -n "$STARTED_OLLAMA_PID" ]] && kill -0 "$STARTED_OLLAMA_PID" 2>/dev/null; then
    kill "$STARTED_OLLAMA_PID" 2>/dev/null || true
    wait "$STARTED_OLLAMA_PID" 2>/dev/null || true
  fi
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

mkdir -p "$LOCAL_BIN"
export PATH="$LOCAL_BIN:$PATH"

log()  { printf '\n[setup] %s\n' "$1"; }
ok()   { printf '[ok]    %s\n' "$1"; }
warn() { printf '[aviso] %s\n' "$1" >&2; }

require_cmd() {
  local cmd="$1"
  local pkg_hint="${2:-$1}"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "[erro] Comando obrigatório '$cmd' não encontrado. Instale '$pkg_hint' e tente novamente." >&2
    exit 1
  fi
}

detect_arch() {
  local machine
  machine="$(uname -m)"
  case "$machine" in
    x86_64|amd64) echo "x86_64" ;;
    aarch64|arm64) echo "aarch64" ;;
    *)
      echo "[erro] Arquitetura não suportada automaticamente: $machine" >&2
      exit 1
      ;;
  esac
}

ensure_ffmpeg() {
  if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
    ok "ffmpeg/ffprobe já disponíveis: $(command -v ffmpeg)"
    return
  fi

  log "Instalando ffmpeg e ffprobe estáticos em $LOCAL_BIN..."
  require_cmd curl curl
  require_cmd tar tar
  require_cmd xz xz-utils

  local arch url
  arch="$(detect_arch)"
  if [[ "$arch" == "x86_64" ]]; then
    url="https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz"
  else
    url="https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-arm64-static.tar.xz"
  fi

  TMP_DIR="$(mktemp -d)"
  curl -fsSL "$url" -o "$TMP_DIR/ffmpeg.tar.xz"
  tar -xJf "$TMP_DIR/ffmpeg.tar.xz" -C "$TMP_DIR"
  local extracted
  extracted="$(find "$TMP_DIR" -maxdepth 1 -type d -name 'ffmpeg-*-static' | head -n1)"
  if [[ -z "$extracted" ]]; then
    echo "[erro] Falha ao extrair ffmpeg estático." >&2
    exit 1
  fi
  install -m 755 "$extracted/ffmpeg" "$LOCAL_BIN/ffmpeg"
  install -m 755 "$extracted/ffprobe" "$LOCAL_BIN/ffprobe"
  ok "ffmpeg e ffprobe instalados em $LOCAL_BIN"
}

load_fnm_path() {
  for dir in "$HOME/.local/share/fnm" "$HOME/.fnm"; do
    if [[ -x "$dir/fnm" ]]; then
      export PATH="$dir:$PATH"
      eval "$("$dir/fnm" env --shell bash)"
      return 0
    fi
  done
  if command -v fnm >/dev/null 2>&1; then
    eval "$(fnm env --shell bash)"
    return 0
  fi
  return 1
}

ensure_node() {
  load_fnm_path || true

  local need_node=1
  if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
    local major
    major="$(node -v | sed -E 's/^v([0-9]+).*/\1/')"
    if [[ "$major" -ge 20 ]]; then
      need_node=0
      ok "Node.js já disponível: $(node -v) ($(command -v node))"
    else
      warn "Node.js $(node -v) é antigo (<20). Instalando Node 22 via fnm..."
    fi
  fi

  if [[ "$need_node" -eq 1 ]]; then
    log "Instalando Node.js 22 via fnm..."
    require_cmd curl curl
    require_cmd unzip unzip
    if ! load_fnm_path; then
      curl -fsSL https://fnm.vercel.app/install | bash -s -- --skip-shell
      load_fnm_path || {
        echo "[erro] fnm instalado, mas não foi encontrado no PATH." >&2
        exit 1
      }
    fi
    fnm install 22
    fnm use 22
    fnm default 22
    ok "Node.js instalado: $(node -v)"
  fi
}

check_chromium_libs() {
  if ! command -v ldconfig >/dev/null 2>&1; then
    return
  fi
  local missing=()
  local cache
  cache="$(ldconfig -p 2>/dev/null || true)"
  for lib in libnss3.so libgbm.so.1 libasound.so.2 libxkbcommon.so.0; do
    if ! grep -q "$lib" <<<"$cache"; then
      missing+=("$lib")
    fi
  done
  if [[ ${#missing[@]} -gt 0 ]]; then
    warn "Bibliotecas compartilhadas de sistema ausentes para o Chromium/Remotion: ${missing[*]}"
    warn "Em Debian/Ubuntu instale: sudo apt update && sudo apt install -y libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2t64"
    warn "Em Arch Linux instale:   sudo pacman -S --needed nss gtk3 libdrm mesa libxkbcommon alsa-lib"
  fi
}

setup_remotion() {
  log "Configurando remotion-studio (npm + browser headless)..."
  pushd "$REPO_ROOT/remotion-studio" >/dev/null
  if [[ -f package-lock.json ]]; then
    npm ci
  else
    npm install
  fi
  npx remotion browser ensure || warn "Não foi possível baixar o browser do Remotion agora; ele será baixado no primeiro render."
  popd >/dev/null
  check_chromium_libs
  ok "remotion-studio pronto"
}

ensure_uv() {
  if command -v uv >/dev/null 2>&1; then
    ok "uv já disponível: $(command -v uv)"
    return
  fi
  log "Instalando uv em $LOCAL_BIN..."
  require_cmd curl curl
  curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$LOCAL_BIN" sh
  ok "uv instalado em $LOCAL_BIN/uv"
}

setup_faceless_toolkit() {
  ensure_uv
  log "Configurando faceless-toolkit (.venv com Python 3.12)..."
  uv python install 3.12
  local venv_dir="$REPO_ROOT/faceless-toolkit/.venv"
  if [[ ! -d "$venv_dir" ]]; then
    uv venv --python 3.12 "$venv_dir"
  fi
  uv pip install --python "$venv_dir/bin/python" -r "$REPO_ROOT/faceless-toolkit/requirements.txt"
  ok "faceless-toolkit pronto ($("$venv_dir/bin/python" --version))"
}

link_rea_video_skill() {
  local skill_src="$1"
  [[ -d "$skill_src" ]] || return 0

  local targets=(
    "$HOME/.claude/skills/rea-video"
    "$HOME/.agents/skills/rea-video"
    "$REPO_ROOT/.opencode/skills/rea-video"
  )
  local dest parent
  for dest in "${targets[@]}"; do
    parent="$(dirname "$dest")"
    mkdir -p "$parent"
    if [[ -d "$dest" && ! -L "$dest" ]]; then
      warn "Skill $dest já existe como diretório real; mantendo."
      continue
    fi
    ln -sfn "$skill_src" "$dest"
  done
}

setup_rea_video() {
  if [[ "$INSTALL_REA_VIDEO" -eq 0 ]]; then
    warn "Setup do rea-video ignorado (--no-rea-video)"
    return
  fi

  local rea_dir="$REPO_ROOT/rea-video"
  if [[ ! -d "$rea_dir" ]]; then
    warn "Diretório rea-video não encontrado; pulando."
    return
  fi

  ensure_uv
  log "Configurando rea-video (.venv com Python 3.12 + OCR)..."
  uv python install 3.12
  local venv_dir="$rea_dir/.venv"
  if [[ ! -d "$venv_dir" ]]; then
    uv venv --python 3.12 "$venv_dir"
  fi

  # rapidocr-onnxruntime instala opencv-python (GUI), que conflita em cv2/ com opencv-python-headless
  uv pip install --python "$venv_dir/bin/python" -e "$rea_dir[ocr]"
  uv pip uninstall --python "$venv_dir/bin/python" opencv-python opencv-contrib-python opencv-contrib-python-headless >/dev/null 2>&1 || true
  uv pip install --python "$venv_dir/bin/python" --force-reinstall --no-deps "opencv-python-headless>=4.8,<5"

  ln -sfn "$venv_dir/bin/rea-video" "$LOCAL_BIN/rea-video"
  link_rea_video_skill "$rea_dir/skills/rea-video"
  ok "rea-video pronto ($("$venv_dir/bin/python" --version), CLI em $LOCAL_BIN/rea-video)"
}

ensure_micromamba() {
  if command -v micromamba >/dev/null 2>&1; then
    MICROMAMBA_BIN="$(command -v micromamba)"
    ok "micromamba já disponível: $MICROMAMBA_BIN"
    return
  fi

  log "Instalando micromamba em $LOCAL_BIN/micromamba..."
  require_cmd curl curl
  require_cmd tar tar
  require_cmd bzip2 bzip2

  local arch mamba_arch
  arch="$(detect_arch)"
  if [[ "$arch" == "x86_64" ]]; then
    mamba_arch="linux-64"
  else
    mamba_arch="linux-aarch64"
  fi

  curl -fsSL "https://micro.mamba.pm/api/micromamba/${mamba_arch}/latest" | \
    tar -xj -C "$LOCAL_BIN" --strip-components=1 bin/micromamba
  chmod +x "$LOCAL_BIN/micromamba"
  MICROMAMBA_BIN="$LOCAL_BIN/micromamba"
  ok "micromamba instalado em $MICROMAMBA_BIN"
}

setup_manim() {
  if [[ "$INSTALL_MANIM" -eq 0 ]]; then
    warn "Instalação do Manim ignorada (--no-manim)."
    return
  fi
  ensure_micromamba
  local env_dir="$REPO_ROOT/manim-studio/.conda-env"
  if [[ -x "$env_dir/bin/manim" ]]; then
    ok "Ambiente Manim já existe em $env_dir"
    return
  fi
  log "Criando ambiente Manim (Python 3.12 + manim) em $env_dir..."
  "$MICROMAMBA_BIN" create -y -p "$env_dir" -f "$REPO_ROOT/manim-studio/environment.yml"
  ok "manim-studio pronto"
}

setup_ai_clis() {
  log "Verificando CLIs de edição (aider e opencode)..."
  if command -v aider >/dev/null 2>&1; then
    ok "aider já disponível: $(command -v aider)"
  else
    log "Instalando aider-chat via uv..."
    uv tool install --python 3.12 aider-chat
    ok "aider instalado em $LOCAL_BIN/aider"
  fi

  if command -v opencode >/dev/null 2>&1; then
    ok "opencode já disponível: $(command -v opencode)"
  else
    log "Instalando opencode-ai via npm global..."
    npm install -g opencode-ai
    ok "opencode instalado: $(command -v opencode || echo 'via npm global')"
  fi
}

setup_ollama() {
  if [[ "$WITH_OLLAMA" -eq 0 ]]; then
    printf '[info]  Ollama + modelo %s (~4.7 GB) não instalado por padrão; use ./setup.sh --with-ollama se desejar IA local.\n' "$OLLAMA_MODEL"
    return
  fi

  local ollama_dir="$HOME/.local/ollama"
  local ollama_bin="$LOCAL_BIN/ollama"

  if command -v ollama >/dev/null 2>&1; then
    ollama_bin="$(command -v ollama)"
    ok "ollama já disponível: $ollama_bin"
  elif [[ -x "$ollama_dir/bin/ollama" ]]; then
    ln -sf "$ollama_dir/bin/ollama" "$LOCAL_BIN/ollama"
    ollama_bin="$LOCAL_BIN/ollama"
    ok "ollama encontrado em $ollama_dir/bin/ollama (link criado em $LOCAL_BIN/ollama)"
  else
    log "Instalando Ollama em espaço de usuário ($ollama_dir)..."
    require_cmd curl curl
    require_cmd tar tar
    require_cmd zstd zstd

    local arch ollama_arch
    arch="$(detect_arch)"
    if [[ "$arch" == "x86_64" ]]; then
      ollama_arch="amd64"
    else
      ollama_arch="arm64"
    fi

    [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]] || TMP_DIR="$(mktemp -d)"
    curl -fsSL "https://ollama.com/download/ollama-linux-${ollama_arch}.tar.zst" -o "$TMP_DIR/ollama.tar.zst"
    mkdir -p "$ollama_dir"
    tar --zstd -xf "$TMP_DIR/ollama.tar.zst" -C "$ollama_dir"
    rm -f "$TMP_DIR/ollama.tar.zst"

    if [[ ! -x "$ollama_dir/bin/ollama" ]]; then
      echo "[erro] Falha ao extrair binário do Ollama em $ollama_dir/bin/ollama." >&2
      exit 1
    fi
    ln -sf "$ollama_dir/bin/ollama" "$LOCAL_BIN/ollama"
    ollama_bin="$LOCAL_BIN/ollama"
    ok "Ollama instalado em $ollama_dir"
  fi

  local real_ollama_bin
  real_ollama_bin="$(readlink -f "$ollama_bin" 2>/dev/null || echo "$ollama_bin")"

  local service_file="$HOME/.config/systemd/user/ollama.service"
  mkdir -p "$(dirname "$service_file")"
  if [[ ! -f "$service_file" ]]; then
    cat >"$service_file" <<EOF
[Unit]
Description=Ollama Service (User Space)
After=network-online.target

[Service]
Type=simple
ExecStart=${real_ollama_bin} serve
Environment="PATH=$HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
Environment="OLLAMA_CONTEXT_LENGTH=32768"
Environment="OLLAMA_KEEP_ALIVE=2m"
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
EOF
    ok "Serviço systemd do usuário criado em $service_file"
  else
    ok "Serviço systemd já existe em $service_file (preservado)"
  fi

  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    if systemctl --user enable --now ollama.service >/dev/null 2>&1; then
      ok "ollama.service habilitado e ativo via systemd --user"
    else
      warn "Não foi possível iniciar ollama.service via systemd --user (sem sessão systemd ativa?)."
    fi
  fi

  if ! "$ollama_bin" list >/dev/null 2>&1; then
    log "Iniciando servidor Ollama temporário para baixar/verificar o modelo..."
    OLLAMA_FLASH_ATTENTION=1 \
    OLLAMA_KV_CACHE_TYPE=q8_0 \
    OLLAMA_CONTEXT_LENGTH=32768 \
    OLLAMA_KEEP_ALIVE=2m \
      "$ollama_bin" serve >/tmp/ollama-setup.log 2>&1 &
    STARTED_OLLAMA_PID=$!

    local ready=0
    for _ in $(seq 1 20); do
      if "$ollama_bin" list >/dev/null 2>&1; then
        ready=1
        break
      fi
      sleep 1
    done
    if [[ "$ready" -ne 1 ]]; then
      echo "[erro] Ollama não respondeu a tempo. Veja /tmp/ollama-setup.log" >&2
      exit 1
    fi
  fi

  if "$ollama_bin" list 2>/dev/null | awk 'NR>1 {print $1}' | grep -Fxq "$OLLAMA_MODEL"; then
    ok "Modelo local $OLLAMA_MODEL já disponível no Ollama"
  else
    log "Baixando modelo local $OLLAMA_MODEL (~4.7 GB)..."
    "$ollama_bin" pull "$OLLAMA_MODEL"
    ok "Modelo $OLLAMA_MODEL pronto"
  fi
}

setup_workspace_files() {
  log "Criando diretórios locais, .env e permissões..."
  mkdir -p \
    "$REPO_ROOT/remotion-studio/public/broll" \
    "$REPO_ROOT/remotion-studio/public/music" \
    "$REPO_ROOT/remotion-studio/public/reference" \
    "$REPO_ROOT/remotion-studio/out" \
    "$REPO_ROOT/faceless-toolkit/assets" \
    "$REPO_ROOT/faceless-toolkit/recordings" \
    "$REPO_ROOT/faceless-toolkit/.secrets" \
    "$REPO_ROOT/bear-pixel-br/plates" \
    "$REPO_ROOT/integrations-api/data" \
    "$REPO_ROOT/publica-dashboard/data" \
    "$REPO_ROOT/rea-video/out" \
    "$REPO_ROOT/manim-studio/media"

  touch "$REPO_ROOT/remotion-studio/public/broll/.gitkeep"

  if [[ ! -f "$REPO_ROOT/.env" && -f "$REPO_ROOT/.env.example" ]]; then
    cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
    warn "Arquivo .env criado a partir de .env.example — preencha OPENROUTER_API_KEY antes de usar recursos de IA."
  fi

  chmod +x \
    "$REPO_ROOT/setup.sh" \
    "$REPO_ROOT/ai-edit.sh" \
    "$REPO_ROOT/ai-reason.sh" \
    "$REPO_ROOT/ai-script.sh" \
    "$REPO_ROOT/manim-studio/render.sh" \
    "$REPO_ROOT/integrations-api/deploy.sh" \
    "$REPO_ROOT/integrations-api/sync_secrets.py"
  find "$REPO_ROOT/faceless-toolkit" -maxdepth 1 \( -name '*.sh' -o -name '*.py' \) -exec chmod +x {} +
  ok "Diretórios e permissões configurados"
}

setup_hyperframes() {
  if [ "$INSTALL_HYPERFRAMES" -eq 0 ]; then
    log "Pulando setup do HyperFrames (--no-hyperframes)."
    return 0
  fi

  local hf_dir="$REPO_ROOT/hyperframes-studio"
  if [ ! -d "$hf_dir" ]; then
    log "Diretório hyperframes-studio não encontrado; pulando."
    return 0
  fi

  log "Instalando dependências do hyperframes-studio..."
  (cd "$hf_dir" && npm install)
  log "Garantindo Chrome Headless Shell do HyperFrames..."
  (cd "$hf_dir" && npx hyperframes browser ensure)
}

main() {
  log "Iniciando setup do ai-video-studio em $REPO_ROOT"
  ensure_ffmpeg
  ensure_node
  setup_remotion
  setup_hyperframes
  setup_faceless_toolkit
  setup_rea_video
  setup_ai_clis
  setup_manim
  setup_ollama
  setup_workspace_files

  cat <<EOF

====================================================================
Setup concluído com sucesso!
====================================================================
1. Se instalou Node/uv/ffmpeg agora, adicione ao seu shell (~/.bashrc ou ~/.zshrc):
     export PATH="\$HOME/.local/bin:\$PATH"
   (e, se o Node foi instalado pelo fnm: eval "\$(fnm env --shell bash)")

2. Configure sua chave no arquivo .env:
     OPENROUTER_API_KEY=...

3. Comandos rápidos para testar:
     cd remotion-studio && npm run build && npm run dev
     cd remotion-studio && npm run render:intro
     rea-video --help
     ./faceless-toolkit/.venv/bin/python faceless-toolkit/rea_bridge.py --help
====================================================================
EOF
}

main
