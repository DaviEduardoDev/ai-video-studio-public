#!/usr/bin/env python3
"""
Gerador de Thumbnails no estilo Renkai BR / Jogos Renkai (1280x720 HD) para o canal Bear Pixel.
Uso:
  python3 make_thumbnail.py <imagem_fundo.jpg> "PS1" "NO LIMITE?" <saida.png> [posicao: bottom|top]
"""
import sys
import os
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter


def create_renkai_thumbnail(
    bg_path: str,
    highlight_word: str,
    white_words: str,
    out_path: str,
    position: str = "bottom",
    add_mascot: bool = False,
):
    im = Image.open(bg_path).convert("RGB")
    # Crop black letterbox bars if present (e.g. 480x360 with 45px top/bottom bars)
    w, h = im.size
    if h == 360 and w == 480:
        im = im.crop((0, 45, 480, 315))
    im = im.resize((1280, 720), Image.LANCZOS)

    # Boost contrast & color saturation for high CTR on YouTube feed
    im = ImageEnhance.Contrast(im).enhance(1.18)
    im = ImageEnhance.Color(im).enhance(1.22)
    im = ImageEnhance.Sharpness(im).enhance(1.35)

    canvas = im.convert("RGBA")

    # Subtle dark gradient at the text zone so the red/white text pops 100%
    grad = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    if position == "bottom":
        for y in range(420, 720):
            alpha = int(((y - 420) / 300.0) ** 1.3 * 195)
            gdraw.line([(0, y), (1280, y)], fill=(0, 0, 0, alpha))
    else:
        for y in range(0, 300):
            alpha = int(((300 - y) / 300.0) ** 1.3 * 185)
            gdraw.line([(0, y), (1280, y)], fill=(0, 0, 0, alpha))

    canvas = Image.alpha_composite(canvas, grad)

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
    ]
    fp = next((p for p in font_candidates if os.path.exists(p)), None)

    # Auto-fit font size so the text spans ~88% of the 1280px width
    font_size = 148
    full_text = f"{highlight_word} {white_words}".strip()
    while font_size > 70:
        f = ImageFont.truetype(fp, font_size)
        dummy_draw = ImageDraw.Draw(canvas)
        bbox = dummy_draw.textbbox((0, 0), full_text, font=f)
        tw = bbox[2] - bbox[0]
        if tw <= 1160:
            break
        font_size -= 6

    f = ImageFont.truetype(fp, font_size)
    draw = ImageDraw.Draw(canvas)
    bbox_full = draw.textbbox((0, 0), full_text, font=f)
    tw = bbox_full[2] - bbox_full[0]
    th = bbox_full[3] - bbox_full[1]

    x_start = (1280 - tw) // 2
    y_start = 525 if position == "bottom" else 55

    # Heavy multi-layer black drop shadow + stroke for extreme legibility
    shadow_layer = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.text(
        (x_start + 8, y_start + 10),
        full_text,
        font=f,
        fill=(0, 0, 0, 240),
        stroke_width=12,
        stroke_fill=(0, 0, 0, 240),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=6))
    canvas = Image.alpha_composite(canvas, shadow_layer)

    draw = ImageDraw.Draw(canvas)
    # Draw highlight word (Red #FF1616)
    draw.text(
        (x_start, y_start),
        highlight_word,
        font=f,
        fill=(255, 22, 22, 255),
        stroke_width=6,
        stroke_fill=(0, 0, 0, 255),
    )
    hw_bbox = draw.textbbox((x_start, y_start), highlight_word + " ", font=f)
    x_white = hw_bbox[2]

    # Draw white words (#FFFFFF)
    draw.text(
        (x_white, y_start),
        white_words,
        font=f,
        fill=(255, 255, 255, 255),
        stroke_width=6,
        stroke_fill=(0, 0, 0, 255),
    )

    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    if add_mascot:
        mascot_path = os.path.join(SCRIPT_DIR, "mascote_transparente_1000x1000.png")
        if os.path.exists(mascot_path):
            m = Image.open(mascot_path).convert("RGBA").resize((130, 130), Image.NEAREST)
            canvas.alpha_composite(m, (1125, 24 if position == "bottom" else 565))

    canvas.convert("RGB").save(out_path, quality=96)
    print(f"Thumbnail gerada com sucesso em: {out_path}")


if __name__ == "__main__":
    if len(sys.argv) >= 5:
        pos = sys.argv[5] if len(sys.argv) >= 6 else "bottom"
        create_renkai_thumbnail(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], pos)
    else:
        # Gera as 2 opções de Thumbnail (Teste A/B do Episódio #01)
        out_dir = os.path.dirname(os.path.abspath(__file__))
        create_renkai_thumbnail(
            "/tmp/thumb_fS3K4sByX9A.jpg",
            "PS1",
            "NO LIMITE!",
            f"{out_dir}/thumb_ep01_opcao_A.png",
            position="bottom",
            add_mascot=True,
        )
        create_renkai_thumbnail(
            "/tmp/thumb_kcUqA32cXcs.jpg",
            "2MB",
            "FEZ ISSO?",
            f"{out_dir}/thumb_ep01_opcao_B.png",
            position="bottom",
            add_mascot=True,
        )
