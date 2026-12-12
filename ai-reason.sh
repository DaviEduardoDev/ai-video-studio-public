#!/usr/bin/env bash
# ==============================================================================
# ai-reason.sh — Planejamento Lógico e Cronograma de Vídeo com DeepSeek R1 (8B Local)
# ==============================================================================
set -e

SYSTEM_PROMPT="Você é o Engenheiro de Lógica e Linha do Tempo do estúdio de vídeo Remotion (30fps / 60fps).
Sua função é calcular com exatidão matemática:
- Conversão de minutagem de áudio para contagem exata de frames (30fps).
- Divisão de blocos de roteiro respeitando a Regra 85/15 (85% gameplay em tela cheia, 15% recortes táteis sobre blur).
- Estruturação de cronogramas para o arquivo timeline.json do Remotion.
- Resolução de conflitos de timing entre narração, B-rolls e transições.
Pense passo a passo com precisão antes de dar o cronograma final."

if [ -t 0 ] && [ $# -eq 0 ]; then
  exec ollama run deepseek-r1:8b "$SYSTEM_PROMPT"
else
  USER_INPUT="$*"
  if [ -z "$USER_INPUT" ]; then
    USER_INPUT="$(cat)"
  fi
  exec ollama run deepseek-r1:8b "$SYSTEM_PROMPT

Problema de Linha do Tempo:
$USER_INPUT"
fi
