#!/usr/bin/env bash
# ==============================================================================
# ai-edit.sh — Atalho Aider em Modo Architect com Claude Sonnet 4.5 + Qwen2.5-Coder
# ==============================================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Carrega variáveis de ambiente do .env se existir
if [ -f "$SCRIPT_DIR/.env" ]; then
  set -a
  source "$SCRIPT_DIR/.env"
  set +a
fi

# Validação amigável da chave da OpenRouter
if [ -z "$OPENROUTER_API_KEY" ] || [ "$OPENROUTER_API_KEY" = "COLE_SUA_CHAVE_AQUI" ]; then
  echo "⚠️  AVISO: OPENROUTER_API_KEY não configurada em $SCRIPT_DIR/.env"
  echo "👉  Abra $SCRIPT_DIR/.env e cole sua chave para utilizar o Claude Sonnet 4.5."
fi

# Modelo principal da OpenRouter (padrão: anthropic/claude-sonnet-4.5)
MODEL="${OPENROUTER_MODEL:-anthropic/claude-sonnet-4.5}"
# Modelo local leve para execução rápida na CPU Ryzen (padrão: qwen2.5-coder:7b)
LOCAL_EDITOR="${LOCAL_EDITOR_MODEL:-qwen2.5-coder:7b}"

echo "🚀 Iniciando Aider Architect:"
echo "   • Arquiteto (Raciocínio & Planejamento): openrouter/$MODEL"
echo "   • Editor (Execução Local Rápida):       ollama_chat/$LOCAL_EDITOR"
echo "   • Prompt Caching:                       Ativado"
echo "------------------------------------------------------------------"

exec aider --architect \
  --model "openrouter/$MODEL" \
  --editor-model "ollama_chat/$LOCAL_EDITOR" \
  --cache-prompts \
  "$@"
