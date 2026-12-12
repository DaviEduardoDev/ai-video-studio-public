#!/usr/bin/env python3
"""
fetch_clean_image.py — Buscador e Validador Visual Inteligente de Imagens (Anti-Watermark)
Canal: Bear Pixel BR / AI Video Studio

Recursos de Alta Fidelidade:
  1. Pré-Filtro Rápido em Python: Remove operadores negativos que quebram o DuckDuckGo
     e descarta domínios comerciais (Shutterstock, Getty, Pinterest, Freepik, etc.).
  2. Validação por Pillow em Memória: Coleta até 4 imagens candidatas com resolução mínima (>= 600px).
  3. Mosaico 2x2 (Contact Sheet 640x640): Monta um grid leve (~35 KB / ~300 tokens) com
     etiquetas visuais [1], [2], [3] e [4] em cada quadrante.
  4. Juiz Visual Multimodal via OpenRouter: O modelo multimodal (padrão google/gemini-2.5-flash)
     analisa o mosaico, rejeita memes/pessoas aleatórias/marcas d'água e escolhe o melhor quadrante.
  5. Salvamento Original em Alta Resolução: A imagem escolhida é salva sem perdas no destino
     remotion-studio/public/broll/<filename>.

Uso:
  ./.venv/bin/python fetch_clean_image.py "Game Boy Advance motherboard PCB ARM7" "gba_motherboard.jpg"
  ./.venv/bin/python fetch_clean_image.py "Tony Hawk Pro Skater 2 GBA box art" "thps2_boxart.jpg"
"""
import argparse
import base64
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageDraw, ImageOps

# Domínios e palavras-chave bloqueadas no pré-filtro Python
BLOCKED_KEYWORDS = [
    "shutterstock", "gettyimages", "istockphoto", "alamy", "freepik",
    "depositphotos", "dreamstime", "pinterest", "123rf", "vectorstock",
    "stock.adobe", "adobestock", "lookmovie", "film", "ator", "actor",
    "calendario", "meme", "tiktok", "watermark", "marca-dagua",
    "stock-photo", "preview", "watermarked", "convite", "lembrancinha",
    "coloring", "colorir", "pastel-frito"
]

HARDWARE_KEYWORDS = {
    "console", "placa", "motherboard", "chip", "processador", "cpu", "gpu",
    "hardware", "cartridge", "cartucho", "controller", "controle", "circuito",
    "pcb", "diagram", "diagrama", "specs", "mips", "rcp", "ram", "silicon",
    "semiconductor", "arch", "microprocessor", "arm7", "arm7tdmi"
}

HISTORICAL_FIGURES = {
    "miyamoto", "aonuma", "kondo", "sakaguchi", "kojima", "mikami", "suzuki",
    "kamiya", "iwata", "yokoi", "itadaki", "takahashi", "nomura", "velez", "dubail"
}

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"


def load_env_variables():
    """Carrega as variáveis do .env do monorepo e do toolkit."""
    script_dir = Path(__file__).resolve().parent
    env_paths = [
        script_dir.parent / ".env",
        script_dir / ".env",
    ]
    for env_path in env_paths:
        if not env_path.exists():
            continue
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip("'\"")
                if key and key not in os.environ:
                    os.environ[key] = val
        except Exception:
            pass


def get_default_broll_dir() -> Path:
    """Localiza a pasta remotion-studio/public/broll relativa ao monorepo."""
    script_dir = Path(__file__).resolve().parent
    candidates = [
        script_dir.parent / "remotion-studio/public/broll",
    ]
    for c in candidates:
        if c.parent.exists():
            c.mkdir(parents=True, exist_ok=True)
            return c
    out = candidates[0]
    out.mkdir(parents=True, exist_ok=True)
    return out


def is_url_blocked(url: str, page_url: str = "") -> bool:
    """Filtro Python estrito contra bancos de imagem, memes e agregadores poluídos."""
    combined = f"{url.lower()} {page_url.lower()}"
    return any(b in combined for b in BLOCKED_KEYWORDS)


def is_hardware_query(query: str) -> bool:
    tokens = set(re.findall(r"\w+", query.lower()))
    return bool(tokens & HARDWARE_KEYWORDS)


def is_historical_figure_query(query: str) -> bool:
    tokens = set(re.findall(r"\w+", query.lower()))
    return bool(tokens & HISTORICAL_FIGURES)


def clean_query_for_search(query: str) -> str:
    """Remove operadores negativos que quebram o DuckDuckGo e limpa espaços."""
    q = re.sub(r"-site:\S+", "", query)
    q = re.sub(r"-watermark", "", q)
    q = re.sub(r"-shorts|-tiktok|-ign|-gamespot|-review", "", q, flags=re.IGNORECASE)
    return " ".join(q.split()).strip()


def search_wikimedia_commons(query: str, max_results: int = 6) -> List[str]:
    """Busca imagens em alta resolução no Wikimedia Commons (livres de marcas d'água)."""
    clean_q = clean_query_for_search(query)
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"file:{clean_q}",
        "gsrnamespace": "6",
        "gsrlimit": str(max_results),
        "prop": "imageinfo",
        "iiprop": "url|size|mime",
    }
    url = f"https://commons.wikimedia.org/w/api.php?{urllib.parse.urlencode(params)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"BearPixelBot/3.0 ({USER_AGENT})"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            urls = []
            for _, page in pages.items():
                imageinfo = page.get("imageinfo", [])
                if imageinfo:
                    info = imageinfo[0]
                    mime = info.get("mime", "")
                    width = info.get("width", 0)
                    height = info.get("height", 0)
                    if mime in ("image/jpeg", "image/png", "image/webp") and min(width, height) >= 500:
                        urls.append(info.get("url"))
            return [u for u in urls if u and not is_url_blocked(u)]
    except Exception:
        return []


def search_wikipedia_article_images(query: str, max_results: int = 4) -> List[str]:
    """Busca páginas da Wikipedia e extrai imagens principais dos artigos."""
    clean_q = clean_query_for_search(query)
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": clean_q,
        "gsrlimit": "2",
        "prop": "pageimages",
        "piprop": "original",
    }
    url = f"https://en.wikipedia.org/w/api.php?{urllib.parse.urlencode(params)}"
    urls = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"BearPixelBot/3.0 ({USER_AGENT})"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            for _, p in pages.items():
                orig = p.get("original", {})
                img_url = orig.get("source")
                if img_url and not is_url_blocked(img_url):
                    urls.append(img_url)
    except Exception:
        pass
    return urls[:max_results]


def search_ddg_clean_images(query: str, max_results: int = 25) -> List[str]:
    """Busca limpa no DuckDuckGo sem operadores negativos na string, filtrando via Python."""
    clean_q = clean_query_for_search(query)
    candidates = []

    # 1. Tenta biblioteca ddgs moderna
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            results = list(ddgs.images(
                clean_q,
                region="wt-wt",
                safesearch="off",
                size="Large",
                max_results=max_results,
            ))
            for r in results:
                img_url = r.get("image", "")
                page_url = r.get("url", "")
                if img_url and not is_url_blocked(img_url, page_url):
                    candidates.append(img_url)
    except Exception:
        pass

    # 2. Fallback para duckduckgo_search se ddgs não retornar
    if not candidates:
        try:
            from duckduckgo_search import DDGS as LegacyDDGS
            with LegacyDDGS() as ddgs:
                results = list(ddgs.images(
                    clean_q,
                    region="wt-wt",
                    safesearch="off",
                    size="Large",
                    max_results=max_results,
                ))
                for r in results:
                    img_url = r.get("image", "")
                    page_url = r.get("url", "")
                    if img_url and not is_url_blocked(img_url, page_url):
                        candidates.append(img_url)
        except Exception:
            pass

    return candidates


def download_candidate(url: str, min_dim: int = 600) -> Optional[Dict[str, Any]]:
    """Baixa em memória (RAM) e valida integridade e resolução com Pillow."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        "Referer": "https://www.google.com/",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10, stream=True)
        if resp.status_code != 200:
            return None

        content = resp.content
        if len(content) < 15_000:  # Descarta thumbnails pequenas / ícones
            return None

        img = Image.open(io.BytesIO(content))
        img.load()

        width, height = img.size
        if min(width, height) < min_dim:
            return None

        return {
            "image": img,
            "raw_bytes": content,
            "url": url,
            "width": width,
            "height": height,
            "format": img.format or "JPEG",
        }
    except Exception:
        return None


def build_contact_sheet(candidates: List[Dict[str, Any]]) -> Tuple[str, Image.Image]:
    """
    Gera um Contact Sheet (Mosaico 2x2) de 640x640 pixels com etiquetas [1] a [4].
    Retorna (base64_jpeg_string, PIL_Image_do_mosaico).
    """
    canvas = Image.new("RGB", (640, 640), (12, 14, 20))
    draw = ImageDraw.Draw(canvas)

    # Coordenadas dos 4 quadrantes de 310x310
    quadrant_boxes = [
        (7, 7),      # [1] Topo-Esquerda
        (323, 7),    # [2] Topo-Direita
        (7, 323),    # [3] Base-Esquerda
        (323, 323),  # [4] Base-Direita
    ]

    for idx, (qx, qy) in enumerate(quadrant_boxes):
        # Borda sutil de marcação do quadrante
        draw.rectangle([qx, qy, qx + 310, qy + 310], outline=(35, 42, 58), width=1)

        if idx < len(candidates):
            cand = candidates[idx]
            cand_img = cand["image"].convert("RGB")
            # Redimensiona sem distorcer usando contain
            thumb = ImageOps.contain(cand_img, (310, 310), Image.Resampling.LANCZOS)
            offset_x = qx + (310 - thumb.width) // 2
            offset_y = qy + (310 - thumb.height) // 2
            canvas.paste(thumb, (offset_x, offset_y))

            # Etiqueta visível no canto superior esquerdo
            draw.rectangle(
                [qx + 6, qy + 6, qx + 48, qy + 34],
                fill=(10, 14, 24),
                outline=(245, 158, 11),
                width=2,
            )
            draw.text((qx + 13, qy + 11), f"[{idx + 1}]", fill=(255, 255, 255))
        else:
            # Quadrante não ocupado
            draw.text((qx + 135, qy + 145), "N/A", fill=(60, 70, 90))

    # Exporta em memória como JPEG otimizado
    buf = io.BytesIO()
    canvas.save(buf, format="JPEG", quality=75, optimize=True)
    b64_str = base64.b64encode(buf.getvalue()).decode("utf-8")
    return b64_str, canvas


def verify_grid_with_vision(
    contact_sheet_b64: str,
    query: str,
    num_candidates: int,
    api_key: str,
    vision_model: str = "google/gemini-2.5-flash",
) -> Dict[str, Any]:
    """
    Submete o mosaico 2x2 ao Juiz Visual Multimodal via OpenRouter.
    Retorna {'best_choice': int (0-4), 'reason': str}.
    """
    prompt_text = (
        f"Você é o Diretor de Arte do canal retrô Bear Pixel BR. Preciso de uma imagem para ilustrar: '{query}'. "
        f"Analise os 4 quadrantes numerados [1], [2], [3] e [4] (temos {num_candidates} imagens presentes). "
        "Rejeite imediatamente fotos de pessoas aleatórias, memes, convites, imagens fora do tema de videogames/hardware "
        "ou imagens com marcas d'água (Shutterstock, Getty, textos promocionais poluentes). "
        "Retorne ESTRITAMENTE um JSON no formato: "
        '{"best_choice": <1, 2, 3, 4 ou 0 se todas forem ruins/irrelevantes>, "reason": "<motivo curto em português>"}'
    )

    req_body = {
        "model": vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{contact_sheet_b64}"
                        },
                    },
                ],
            }
        ],
        "temperature": 0.1,
        "max_tokens": 160,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ai-video-studio",
        "X-Title": "Bear Pixel BR - Visual Judge",
    }

    try:
        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps(req_body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()

            if "```json" in content:
                content = content.split("```json", 1)[1].split("```", 1)[0].strip()
            elif "```" in content:
                content = content.split("```", 1)[1].split("```", 1)[0].strip()

            parsed = json.loads(content)
            choice = int(parsed.get("best_choice", 0))
            reason = str(parsed.get("reason", "Sem justificativa")).strip()

            if choice < 0 or choice > num_candidates:
                choice = 0
            return {"best_choice": choice, "reason": reason}
    except Exception as e:
        print(f"    ⚠️ [Juiz Visual - Falha API]: {e}")
        return {"best_choice": 0, "reason": f"Erro de comunicação com a API de visão: {e}"}


def save_candidate_image(cand: Dict[str, Any], output_path: Path) -> Path:
    """Converte e salva a imagem original em alta resolução no formato correto."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = cand["image"]
    ext = output_path.suffix.lower()

    if ext in (".jpg", ".jpeg"):
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(output_path, "JPEG", quality=95, optimize=True)
    elif ext == ".png":
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        img.save(output_path, "PNG", optimize=True)
    elif ext == ".webp":
        img.save(output_path, "WEBP", quality=95)
    else:
        output_path.write_bytes(cand["raw_bytes"])

    return output_path


def fetch_clean_image(
    query: str,
    output_filename: str,
    min_dim: int = 600,
    force: bool = False,
    broll_dir: Optional[Path] = None,
    use_vision: bool = True,
    vision_model: Optional[str] = None,
) -> Optional[Path]:
    """
    Função principal:
      1. Coleta candidatos limpos da web (Wikimedia + DDG filtrado).
      2. Agrupa em lotes de 4 candidatas válidas (Pillow).
      3. Gera o Mosaico 2x2 e submete ao Juiz Visual multimodal (OpenRouter).
      4. Salva a candidata aprovada em alta definição.
    """
    load_env_variables()

    if not broll_dir:
        broll_dir = get_default_broll_dir()

    out_file = broll_dir / output_filename
    if out_file.exists() and not force:
        print(f"[fetch_clean_image] Arquivo já existe: {out_file.name} (use --force para sobrescrever)")
        return out_file

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not vision_model:
        vision_model = os.environ.get("OPENROUTER_VISION_MODEL", "google/gemini-2.5-flash").strip()

    has_vision = bool(use_vision and api_key and api_key != "COLE_SUA_CHAVE_AQUI")

    print(f"\n🔍 [Busca de Imagem Limpa] Query: '{query}'")
    print(f"   Destino: {out_file.name}")
    print(f"   Juiz Visual: {'ATIVO (' + vision_model + ')' if has_vision else 'DESATIVADO (Fallback Direto)'}")

    candidate_urls: List[str] = []

    # 1. Se for hardware ou figura histórica, consulta Wikimedia Commons e Wikipedia
    if is_hardware_query(query) or is_historical_figure_query(query):
        wiki_commons = search_wikimedia_commons(query, max_results=6)
        candidate_urls.extend(wiki_commons)

        wiki_articles = search_wikipedia_article_images(query, max_results=3)
        for u in wiki_articles:
            if u not in candidate_urls:
                candidate_urls.append(u)

    # 2. Busca no DuckDuckGo com query limpa e filtro de domínios via Python
    ddg_urls = search_ddg_clean_images(query, max_results=30)
    for u in ddg_urls:
        if u not in candidate_urls:
            candidate_urls.append(u)

    if not candidate_urls:
        print(f"❌ Nenhuma URL candidata encontrada para: '{query}'")
        return None

    # Iterador sobre a lista de URLs
    url_idx = 0
    max_batches = 2

    for batch_num in range(1, max_batches + 1):
        print(f"\n📦 [Lote {batch_num}/{max_batches}] Baixando até 4 candidatas em memória (>= {min_dim}px)...")
        current_candidates: List[Dict[str, Any]] = []

        while url_idx < len(candidate_urls) and len(current_candidates) < 4:
            cand_url = candidate_urls[url_idx]
            url_idx += 1

            cand = download_candidate(cand_url, min_dim=min_dim)
            if cand:
                current_candidates.append(cand)
                print(f"   [{len(current_candidates)}/4] Candidata válida: {cand['width']}x{cand['height']} ({cand['url'].split('?')[0][-45:]})")

        if not current_candidates:
            print("   ⚠️ Nenhuma imagem válida neste lote.")
            break

        # Se não tiver IA de visão configurada, seleciona a primeira válida do primeiro lote
        if not has_vision:
            chosen = current_candidates[0]
            save_candidate_image(chosen, out_file)
            print(f"🎉 Imagem salva com sucesso (modo sem IA): {out_file}")
            return out_file

        # Monta o Mosaico 2x2
        print(f"🖼️  Montando Mosaico 2x2 ({len(current_candidates)} imagens)...")
        contact_sheet_b64, _ = build_contact_sheet(current_candidates)

        # Consulta o Juiz Visual
        print(f"👁️  Consultando Juiz Visual no OpenRouter ({vision_model})...")
        judgement = verify_grid_with_vision(
            contact_sheet_b64=contact_sheet_b64,
            query=query,
            num_candidates=len(current_candidates),
            api_key=api_key,
            vision_model=vision_model,
        )

        choice = judgement["best_choice"]
        reason = judgement["reason"]

        if choice > 0 and choice <= len(current_candidates):
            chosen = current_candidates[choice - 1]
            print(f"🎨 [Juiz Visual APROVOU] Quadrante [{choice}] escolhido!")
            print(f"   Motivo: \"{reason}\"")
            print(f"   Origem: {chosen['url']}")
            save_candidate_image(chosen, out_file)
            print(f"🎉 Imagem limpa e validada salva com sucesso em: {out_file}")
            return out_file
        else:
            print(f"🚫 [Juiz Visual REJEITOU] Nenhuma imagem do lote {batch_num} condiz com a query.")
            print(f"   Motivo: \"{reason}\"")

    # Fallback final se esgotou os lotes: tenta uma query refinada mais explícita
    if not query.lower().endswith("retro video game hardware"):
        refined_query = f"{clean_query_for_search(query)} retro video game hardware"
        print(f"\n🔄 [Tentativa Final] Refinando query para: '{refined_query}'...")
        return fetch_clean_image(
            query=refined_query,
            output_filename=output_filename,
            min_dim=400,  # tolerância para itens raros
            force=force,
            broll_dir=broll_dir,
            use_vision=use_vision,
            vision_model=vision_model,
        )

    print(f"❌ Não foi possível obter nenhuma imagem aprovada pelo Juiz Visual para '{query}'.")
    return None


def main():
    parser = argparse.ArgumentParser(description="Baixador e Juiz Visual de Imagens Limpas (Anti-Watermark) para o Bear Pixel BR")
    parser.add_argument("query", help="Termo de busca (ex: 'Game Boy Advance motherboard PCB ARM7')")
    parser.add_argument("output", help="Nome do arquivo de saída (ex: 'gba_motherboard.jpg')")
    parser.add_argument("--min-dim", type=int, default=600, help="Resolução mínima no menor lado (padrão: 600px)")
    parser.add_argument("--force", action="store_true", help="Sobrescrever arquivo se já existir")
    parser.add_argument("--no-vision", action="store_true", help="Desabilitar validação visual por IA")
    parser.add_argument("--vision-model", default=None, help="Modelo multimodal do OpenRouter (padrão: google/gemini-2.5-flash)")
    args = parser.parse_args()

    res = fetch_clean_image(
        query=args.query,
        output_filename=args.output,
        min_dim=args.min_dim,
        force=args.force,
        use_vision=not args.no_vision,
        vision_model=args.vision_model,
    )
    if res is None:
        sys.exit(1)


if __name__ == "__main__":
    main()
