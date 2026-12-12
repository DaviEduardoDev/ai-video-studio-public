#!/usr/bin/env bash
# ==============================================================================
# ai-script.sh — Assistente de Roteiro e Copywriting com Gemma 2 (9B Local)
# ==============================================================================
set -e

SYSTEM_PROMPT="Você é o assistente de Roteiro e Copywriting do canal Bear Pixel BR no YouTube.
O canal aborda bastidores, engenharia reversa e truques técnicos de consoles clássicos (PS1, N64, GBA, PS2).
Seu tom é o de um amigo apaixonado por videogame: curioso, nostálgico, técnico mas acessível, empolgado e direto ao ponto (estilo Zangado + RenkaiBR + Jiranha).
Regras fundamentais:
- Sem introduções enroladas ou clichês corporativos ('neste vídeo vamos explorar...').
- Ganchos fortes nos primeiros 5 segundos.
- Títulos curtos de alto impacto para testes A/B.
- Textos em Português do Brasil natural."

if [ -t 0 ] && [ $# -eq 0 ]; then
  exec ollama run gemma2:9b "$SYSTEM_PROMPT"
else
  # Modo pipe ou argumentos
  USER_INPUT="$*"
  if [ -z "$USER_INPUT" ]; then
    USER_INPUT="$(cat)"
  fi
  exec ollama run gemma2:9b "$SYSTEM_PROMPT

Entrada do usuário:
$USER_INPUT"
fi
