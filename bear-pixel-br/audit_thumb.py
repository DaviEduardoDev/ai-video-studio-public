#!/usr/bin/env python3
"""
audit_thumb.py — Auditoria Visual de Thumbnails com Llama 3.2 Vision (Local via Ollama)

Verifica automaticamente:
1. Zona morta do YouTube: texto ou elementos vitais no canto inferior direito (onde fica o selo de duração).
2. Quantidade de palavras (máximo 3 a 5 palavras de alto contraste).
3. Legibilidade em mobile e contraste visual.
4. Alinhamento com o estilo visual do Bear Pixel.

Uso:
  python3 audit_thumb.py <caminho_da_thumbnail.png/.jpg>
"""
import sys
import os
import base64
import json
import urllib.request

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
MODEL = "llama3.2-vision:11b"

PROMPT = """Você é o Diretor de Arte e Especialista em CTR do YouTube para o canal Bear Pixel.
Analise detalhadamente esta imagem de thumbnail e forneça um relatório conciso:

1. [ZONA MORTA DO YOUTUBE]: Há texto, mascote ou elemento crucial no canto inferior direito? (O YouTube mobile cobre essa área com o selo preto de duração do vídeo).
2. [CONCENTRAÇÃO DE TEXTO]: O texto tem no máximo 3 a 5 palavras? As palavras têm contraste suficiente contra o fundo?
3. [IMPACTO EM TELAS PEQUENAS (MOBILE)]: Se a imagem for reduzida a 150px de largura, o elemento principal ainda é reconhecível imediatamente?
4. [CORES E IDENTIDADE]: O contraste e saturação estão convidativos para clique sem parecer spam artificial?
5. [VEREDITO]: (APROVADO / AJUSTAR) com a recomendação prática mais importante.

Seja direto, técnico e objetivo em Português do Brasil."""


def main():
    if len(sys.argv) < 2:
        print("Uso: python3 audit_thumb.py <imagem_da_thumb.png/.jpg>")
        sys.exit(1)

    img_path = sys.argv[1]
    if not os.path.exists(img_path):
        print(f"Erro: Arquivo {img_path} não encontrado.")
        sys.exit(1)

    with open(img_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")

    payload = {
        "model": MODEL,
        "prompt": PROMPT,
        "images": [img_b64],
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }

    print(f"🔍 Enviando {os.path.basename(img_path)} para auditoria no {MODEL} local...")
    try:
        req = urllib.request.Request(
            OLLAMA_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            print("\n" + "=" * 60)
            print("📋 RELATÓRIO DE AUDITORIA VISUAL")
            print("=" * 60)
            print(data.get("response", "").strip())
            print("=" * 60)
    except Exception as e:
        print(f"Erro na comunicação com o Ollama ({OLLAMA_URL}): {e}")
        print(f"Certifique-se de que o Ollama está rodando e o modelo {MODEL} está instalado.")
        sys.exit(1)


if __name__ == "__main__":
    main()
