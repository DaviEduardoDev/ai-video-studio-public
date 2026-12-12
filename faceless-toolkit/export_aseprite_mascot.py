#!/usr/bin/env python3
"""
Inspeciona e exporta o arquivo original `.aseprite` / `.ase` do mascote Bear Pixel BR
para assets nativos prontos para o Remotion em 1080p (escala inteira Nearest Neighbor).

Saídas geradas:
  - remotion-studio/public/branding/bear_spritesheet.png
  - remotion-studio/public/branding/bear_spritesheet.json
  - remotion-studio/public/branding/layer_<nome>.png
  - remotion-studio/src/mascot-pixels.json
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import unicodedata
import zlib
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ASE_SEARCH_DIRS = [
    REPO_ROOT / "bear-pixel-br",
    Path.home(),
]
DEFAULT_OUT_DIR = REPO_ROOT / "remotion-studio/public/branding"
DEFAULT_PIXELS_JSON = REPO_ROOT / "remotion-studio/src/mascot-pixels.json"

LAYER_FLAG_VISIBLE = 0x01
LAYER_FLAG_EDITABLE = 0x02
LAYER_FLAG_LOCK_MOVEMENT = 0x04
LAYER_FLAG_BACKGROUND = 0x08

NEAREST_RESAMPLE = getattr(Image, "Resampling", Image).NEAREST


@dataclass
class AseLayer:
    index: int
    name: str
    layer_type: int
    flags: int
    child_level: int
    blend_mode: int
    opacity: int

    @property
    def visible(self) -> bool:
        return bool(self.flags & LAYER_FLAG_VISIBLE)

    @property
    def slug(self) -> str:
        return slugify(self.name)


@dataclass
class AseTag:
    name: str
    from_frame: int
    to_frame: int
    direction: str
    repeat: int
    color_hex: str


@dataclass
class AseCel:
    layer_index: int
    x: int
    y: int
    opacity: int
    cel_type: int
    z_index: int
    image: Optional[Image.Image] = None
    linked_frame: Optional[int] = None


@dataclass
class AseFrame:
    index: int
    duration_ms: int
    cels: Dict[int, AseCel] = field(default_factory=dict)


@dataclass
class AsepriteDocument:
    path: Path
    width: int
    height: int
    bpp: int
    transparent_index: int
    layers: List[AseLayer]
    frames: List[AseFrame]
    tags: List[AseTag]
    palette: List[Tuple[int, int, int, int]]


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text)
    ascii_str = norm.encode("ascii", "ignore").decode("ascii").lower()
    clean = re.sub(r"[^a-z0-9]+", "_", ascii_str).strip("_")
    return clean or "layer"


def rgba_to_hex(rgba: Tuple[int, int, int, int]) -> str:
    return f"#{rgba[0]:02X}{rgba[1]:02X}{rgba[2]:02X}"


def find_aseprite_binary() -> Optional[str]:
    """Procura o binário CLI `aseprite` no PATH, Flatpak ou Steam."""
    found = shutil.which("aseprite")
    if found:
        return found

    candidates = [
        Path.home() / ".local/share/Steam/steamapps/common/Aseprite/aseprite",
        Path("/usr/bin/aseprite"),
        Path("/usr/local/bin/aseprite"),
    ]
    for c in candidates:
        if c.exists() and c.is_file():
            return str(c)
    return None


def find_mascot_aseprite_file(explicit: Optional[Path] = None) -> Path:
    """Localiza o arquivo .aseprite / .ase do mascote ignorando Lixeira."""
    if explicit is not None:
        if not explicit.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {explicit}")
        return explicit.resolve()

    preferred = REPO_ROOT / "bear-pixel-br/mascote_bear_pixel.aseprite"
    if preferred.exists():
        return preferred.resolve()

    for base in DEFAULT_ASE_SEARCH_DIRS:
        if not base.exists():
            continue
        for pat in ("*.aseprite", "*.ase"):
            for candidate in sorted(base.rglob(pat)):
                s = str(candidate)
                if "/.local/share/Trash/" in s or "/node_modules/" in s:
                    continue
                if "bear" in candidate.name.lower() or "mascote" in candidate.name.lower():
                    return candidate.resolve()

    raise FileNotFoundError(
        "Nenhum arquivo .aseprite/.ase do mascote foi encontrado no workspace."
    )


def _decode_raw_pixels(
    raw: bytes,
    w: int,
    h: int,
    bpp: int,
    palette: List[Tuple[int, int, int, int]],
    transparent_index: int,
    is_bg_layer: bool,
) -> Image.Image:
    if bpp == 32:
        return Image.frombytes("RGBA", (w, h), raw)

    rgba_bytes = bytearray(w * h * 4)
    if bpp == 16:
        for i in range(w * h):
            v, a = struct.unpack_from("<BB", raw, i * 2)
            idx = i * 4
            rgba_bytes[idx : idx + 4] = bytes((v, v, v, a))
    elif bpp == 8:
        for i, pal_idx in enumerate(raw[: w * h]):
            idx = i * 4
            if not is_bg_layer and pal_idx == transparent_index:
                rgba_bytes[idx : idx + 4] = b"\x00\x00\x00\x00"
            elif pal_idx < len(palette):
                r, g, b, a = palette[pal_idx]
                rgba_bytes[idx : idx + 4] = bytes((r, g, b, a))
            else:
                rgba_bytes[idx : idx + 4] = b"\x00\x00\x00\x00"
    else:
        raise ValueError(f"Color depth não suportado: {bpp} bpp")

    return Image.frombytes("RGBA", (w, h), bytes(rgba_bytes))


def parse_aseprite(path: Path) -> AsepriteDocument:
    """Parser binário nativo para arquivos `.ase` / `.aseprite` (Spec oficial Aseprite)."""
    data = path.read_bytes()
    if len(data) < 128:
        raise ValueError(f"Arquivo Aseprite inválido ou corrompido (<128 bytes): {path}")

    (
        _file_size,
        magic,
        num_frames,
        width,
        height,
        bpp,
        _flags,
        _speed,
        _z0,
        _z1,
        transparent_index,
        _ign,
        _ncolors,
        _pw,
        _ph,
        _gx,
        _gy,
        _gw,
        _gh,
    ) = struct.unpack_from("<IHHHHHIHIIB3sHBBhhHH", data, 0)

    if magic != 0xA5E0:
        raise ValueError(f"Assinatura mágica Aseprite inválida: {hex(magic)} em {path}")

    palette: List[Tuple[int, int, int, int]] = [(0, 0, 0, 255)] * 256
    layers: List[AseLayer] = []
    tags: List[AseTag] = []
    frames: List[AseFrame] = []
    tag_dirs = ("forward", "reverse", "pingpong", "pingpong_reverse")

    pos = 128
    for frame_idx in range(num_frames):
        f_bytes, f_magic, old_chunks, f_dur, _pad, new_chunks = struct.unpack_from(
            "<IHHH2sI", data, pos
        )
        if f_magic != 0xF1FA:
            raise ValueError(f"Magic de frame inválido ({hex(f_magic)}) no frame {frame_idx}")
        chunk_count = new_chunks if new_chunks != 0 else old_chunks
        frame = AseFrame(index=frame_idx, duration_ms=max(1, f_dur))

        cpos = pos + 16
        for _ in range(chunk_count):
            c_size, c_type = struct.unpack_from("<IH", data, cpos)
            payload = data[cpos + 6 : cpos + c_size]

            if c_type == 0x2004:  # Layer chunk
                lflags, ltype, child_lvl, _dw, _dh, blend, opacity, _ = struct.unpack_from(
                    "<HHHHHHB3s", payload, 0
                )
                slen = struct.unpack_from("<H", payload, 16)[0]
                lname = payload[18 : 18 + slen].decode("utf-8", errors="replace")
                layers.append(
                    AseLayer(
                        index=len(layers),
                        name=lname,
                        layer_type=ltype,
                        flags=lflags,
                        child_level=child_lvl,
                        blend_mode=blend,
                        opacity=opacity,
                    )
                )

            elif c_type == 0x2019:  # New Palette chunk
                _psize, first, last = struct.unpack_from("<III", payload, 0)
                ppos = 20  # 12 + 8 reserved bytes
                for idx in range(first, last + 1):
                    has_name = struct.unpack_from("<H", payload, ppos)[0]
                    r, g, b, a = struct.unpack_from("<BBBB", payload, ppos + 2)
                    if idx >= len(palette):
                        palette.extend([(0, 0, 0, 255)] * (idx - len(palette) + 1))
                    palette[idx] = (r, g, b, a)
                    ppos += 6
                    if has_name & 1:
                        nlen = struct.unpack_from("<H", payload, ppos)[0]
                        ppos += 2 + nlen

            elif c_type in (0x0004, 0x0011):  # Old Palette chunk
                packets = struct.unpack_from("<H", payload, 0)[0]
                ppos = 2
                color_idx = 0
                mult = 4 if c_type == 0x0011 else 1
                for _p in range(packets):
                    skip = payload[ppos]
                    count = payload[ppos + 1] or 256
                    ppos += 2
                    color_idx += skip
                    for c in range(count):
                        r, g, b = payload[ppos : ppos + 3]
                        if c_type == 0x0011:
                            r = min(255, r * mult)
                            g = min(255, g * mult)
                            b = min(255, b * mult)
                        if color_idx + c < len(palette):
                            palette[color_idx + c] = (r, g, b, 255)
                        ppos += 3
                    color_idx += count

            elif c_type == 0x2018:  # Tags chunk
                ntags = struct.unpack_from("<H", payload, 0)[0]
                tpos = 10  # WORD + 8 reserved
                for _t in range(ntags):
                    f_from, f_to, ldir, repeat = struct.unpack_from("<HHBH", payload, tpos)
                    rgb = payload[tpos + 13 : tpos + 16]
                    tlen = struct.unpack_from("<H", payload, tpos + 17)[0]
                    tname = payload[tpos + 19 : tpos + 19 + tlen].decode("utf-8", errors="replace")
                    tpos += 19 + tlen
                    tags.append(
                        AseTag(
                            name=tname,
                            from_frame=f_from,
                            to_frame=f_to,
                            direction=tag_dirs[ldir] if ldir < len(tag_dirs) else "forward",
                            repeat=repeat,
                            color_hex=f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}",
                        )
                    )

            elif c_type == 0x2005:  # Cel chunk
                li, x, y, cop, ctype, zidx = struct.unpack_from("<HhhBHh", payload, 0)
                is_bg = li < len(layers) and bool(layers[li].flags & LAYER_FLAG_BACKGROUND)
                if ctype == 0:  # Raw Image
                    w, h = struct.unpack_from("<HH", payload, 16)
                    raw = payload[20 : 20 + w * h * (bpp // 8)]
                    img = _decode_raw_pixels(raw, w, h, bpp, palette, transparent_index, is_bg)
                    frame.cels[li] = AseCel(li, x, y, cop, ctype, zidx, image=img)
                elif ctype == 1:  # Linked Cel
                    linked_f = struct.unpack_from("<H", payload, 16)[0]
                    frame.cels[li] = AseCel(li, x, y, cop, ctype, zidx, linked_frame=linked_f)
                elif c_type == 0x2005 and ctype == 2:  # Compressed Image
                    w, h = struct.unpack_from("<HH", payload, 16)
                    raw = zlib.decompress(payload[20:])
                    img = _decode_raw_pixels(raw, w, h, bpp, palette, transparent_index, is_bg)
                    frame.cels[li] = AseCel(li, x, y, cop, ctype, zidx, image=img)

            cpos += c_size

        frames.append(frame)
        pos += f_bytes

    return AsepriteDocument(
        path=path,
        width=width,
        height=height,
        bpp=bpp,
        transparent_index=transparent_index,
        layers=layers,
        frames=frames,
        tags=tags,
        palette=palette,
    )


def render_layer_frame(doc: AsepriteDocument, frame_idx: int, layer_idx: int) -> Image.Image:
    """Renderiza uma única layer do frame no tamanho exato do canvas original."""
    canvas = Image.new("RGBA", (doc.width, doc.height), (0, 0, 0, 0))
    frame = doc.frames[frame_idx]
    cel = frame.cels.get(layer_idx)
    if cel is None:
        return canvas

    src_cel = cel
    if cel.cel_type == 1 and cel.linked_frame is not None and cel.linked_frame < len(doc.frames):
        src_cel = doc.frames[cel.linked_frame].cels.get(layer_idx, cel)

    if src_cel.image is None:
        return canvas

    img = src_cel.image.copy()
    layer_opacity = doc.layers[layer_idx].opacity if layer_idx < len(doc.layers) else 255
    combined_alpha = (cel.opacity / 255.0) * (layer_opacity / 255.0)
    if combined_alpha < 0.999:
        r, g, b, a = img.split()
        a = a.point(lambda v: int(v * combined_alpha))
        img = Image.merge("RGBA", (r, g, b, a))

    canvas.paste(img, (src_cel.x, src_cel.y), img)
    return canvas


def strip_uniform_studio_backdrop(img: Image.Image) -> Tuple[Image.Image, bool]:
    """
    Se o arquivo foi salvo com cor sólida opaca nos 4 cantos (ex.: #203C56 em layer achatada),
    remove apenas o fundo conectado às bordas e converte a sombra do chão para preto translúcido.
    """
    w, h = img.size
    out = img.copy()
    px = out.load()

    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if any(c[3] == 0 for c in corners) or len(set(corners)) != 1:
        return out, False

    bg_color = corners[0]
    visited = bytearray(w * h)
    q = deque([(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)])
    while q:
        x, y = q.popleft()
        pos = y * w + x
        if visited[pos]:
            continue
        if px[x, y] != bg_color:
            continue
        visited[pos] = 1
        px[x, y] = (0, 0, 0, 0)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny * w + nx]:
                q.append((nx, ny))

    # Normaliza pixels de sombra cinza-chumbo pré-multiplicados sobre fundo (#313B44 / #393B3C)
    # no chão abaixo da cabeça para sombra preta translúcida fiel ao banner do canal.
    for y in range(max(0, h - 8), h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 0 and max(abs(r - g), abs(g - b), abs(r - b)) <= 22 and max(r, g, b) < 90:
                alpha = 140 if (r, g, b) == (49, 59, 68) else 95
                px[x, y] = (0, 0, 0, alpha)

    return out, True


def composite_frame(doc: AsepriteDocument, frame_idx: int) -> Tuple[Image.Image, Dict[str, Image.Image]]:
    """Compõe todas as layers visíveis do frame respeitando z-index e ordem de camadas."""
    composite = Image.new("RGBA", (doc.width, doc.height), (0, 0, 0, 0))
    layer_images: Dict[str, Image.Image] = {}

    render_order: List[Tuple[int, int, AseLayer]] = []
    frame = doc.frames[frame_idx]
    for li, layer in enumerate(doc.layers):
        if layer.layer_type != 0 or not layer.visible:
            continue
        cel = frame.cels.get(li)
        z = cel.z_index if cel is not None else 0
        render_order.append((li + z, li, layer))
    render_order.sort(key=lambda item: (item[0], item[1]))

    for _order_val, li, layer in render_order:
        layer_img = render_layer_frame(doc, frame_idx, li)
        if len(doc.layers) == 1:
            layer_img, stripped = strip_uniform_studio_backdrop(layer_img)
            if stripped and frame_idx == 0:
                print(
                    f"[Aseprite] Fundo sólido uniforme detectado em '{layer.name}' -> "
                    "convertido em transparência limpa."
                )
        layer_images[layer.name] = layer_img
        composite = Image.alpha_composite(composite, layer_img)

    return composite, layer_images


def _classify_mascot_pixel(x: int, y: int, rgba: Tuple[int, int, int, int]) -> str:
    """Mapeia cada pixel real do mascote 50x50 em camadas semânticas para secondary motion."""
    r, g, b, a = rgba
    if a == 0:
        return "empty"

    # 1. Sombra no chão (rows 42..49)
    if y >= 42:
        return "sombra"

    # 2. Olhos (olho esquerdo x=19..21, olho direito x=27..29, y=27..29)
    if 27 <= y <= 29 and ((19 <= x <= 21) or (27 <= x <= 29)):
        return "olhos"

    # 3. Boné xadrez laranja + aba (y=14..26) mantendo as orelhas no corpo_cabeca
    is_left_ear = 15 <= y <= 20 and (x <= 17 and not (y == 17 and x == 17) and not (y in (18, 19, 20) and x >= 16))
    is_right_ear = 15 <= y <= 20 and (x >= 30 and not (y == 17 and x == 30) and not (y in (18, 19, 20) and x <= 31))
    is_shared_ear_top = y in (14, 15, 16) and (x <= 18 or x >= 29)
    if y <= 25 and not is_left_ear and not is_right_ear and not is_shared_ear_top:
        return "bone"
    if y == 26 and 16 <= x <= 32:
        return "bone"

    # 4. Cachecol xadrez diagonal no pescoço (y=37..40, apenas pixels laranja reais #DF7126)
    if 37 <= y <= 40 and 18 <= x <= 22 and r > 180 and g > 80 and b < 75:
        return "cachecol"

    # 5. Corpo / Cabeça / Orelhas / Focinho / Nariz
    return "corpo_cabeca"


def decompose_semantic_layers(sprite_img: Image.Image) -> Tuple[Dict[str, Image.Image], Dict[Tuple[int, int], str]]:
    """
    Separa uma camada achatada 50x50 nas camadas semânticas reais sem perder pixels,
    adicionando preenchimento de pele/pelo atrás do boné, olhos e cachecol para evitar frestas
    durante secondary motion de 2 frames.
    """
    w, h = sprite_img.size
    if (w, h) != (50, 50):
        return {}, {}

    names = ("sombra", "corpo_cabeca", "cachecol", "olhos", "olhos_blink", "bone")
    layers = {name: Image.new("RGBA", (w, h), (0, 0, 0, 0)) for name in names}
    px_map: Dict[Tuple[int, int], str] = {}
    src = sprite_img.load()
    fur_color = (102, 57, 49, 255)  # #663931 real da pelagem do mascote

    for y in range(h):
        for x in range(w):
            rgba = src[x, y]
            if rgba[3] == 0:
                continue
            target = _classify_mascot_pixel(x, y, rgba)
            if target == "empty":
                continue
            layers[target].putpixel((x, y), rgba)
            px_map[(x, y)] = target

    # Preenche atrás dos olhos, cachecol e contorno da testa sob o boné no corpo_cabeca
    # para impedir frestas quando boné/cachecol/olhos animam com atraso de frames.
    body_px = layers["corpo_cabeca"].load()
    for y in range(27, 30):
        for x in list(range(19, 22)) + list(range(27, 30)):
            body_px[x, y] = fur_color
    for x, y in ((19, 37), (18, 38), (20, 38), (19, 39), (21, 39), (20, 40), (22, 40)):
        body_px[x, y] = fur_color
    # Fundo escuro discreto atrás dos 3 quadradinhos translúcidos do cachecol
    for x, y in ((19, 38), (20, 39), (21, 40)):
        body_px[x, y] = (74, 41, 35, 255)  # #4A2923 tom real do pescoço
    # Topo contínuo da cabeça sob o boné (estritamente dentro da silhueta coberta pelo boné)
    for y in range(21, 27):
        for x in range(16, 33):
            if body_px[x, y][3] == 0:
                body_px[x, y] = (
                    (0, 0, 0, 255) if y == 21 or x in (16, 32) else fur_color
                )

    # Gera frame de piscada pixel-perfect na camada olhos_blink (pálpebra fechada 1px preta)
    blink_px = layers["olhos_blink"].load()
    for eye_x0 in (19, 27):
        for dx in range(3):
            blink_px[eye_x0 + dx, 27] = fur_color
            blink_px[eye_x0 + dx, 28] = (74, 41, 35, 255)
            blink_px[eye_x0 + dx, 29] = (0, 0, 0, 255)

    return layers, px_map


def export_assets(
    ase_path: Path,
    out_dir: Path,
    pixels_json_path: Path,
    scale: int,
) -> Dict[str, object]:
    doc = parse_aseprite(ase_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    pixels_json_path.parent.mkdir(parents=True, exist_ok=True)

    sw = doc.width * scale
    sh = doc.height * scale
    cols = max(1, min(len(doc.frames), 8))
    rows = (len(doc.frames) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * sw, rows * sh), (0, 0, 0, 0))

    frames_meta: Dict[str, Dict[str, object]] = {}
    first_composite: Optional[Image.Image] = None
    exported_layers: List[Dict[str, object]] = []

    for fi, frame in enumerate(doc.frames):
        comp_1x, per_layer_1x = composite_frame(doc, fi)
        if fi == 0:
            first_composite = comp_1x
            # Exporta camadas nativas exatamente como estão no .aseprite
            for layer in doc.layers:
                if layer.layer_type != 0 or not layer.visible:
                    continue
                l_img_1x = per_layer_1x[layer.name]
                fname = f"layer_{layer.slug}.png"
                l_img_1x.resize((sw, sh), NEAREST_RESAMPLE).save(out_dir / fname)
                exported_layers.append(
                    {
                        "name": layer.name,
                        "slug": layer.slug,
                        "file": f"branding/{fname}",
                        "opacity": layer.opacity,
                        "blendMode": layer.blend_mode,
                        "source": "native",
                    }
                )

        scaled_frame = comp_1x.resize((sw, sh), NEAREST_RESAMPLE)
        col = fi % cols
        row = fi // cols
        x_off = col * sw
        y_off = row * sh
        sheet.paste(scaled_frame, (x_off, y_off), scaled_frame)

        frame_key = f"mascote_{fi:04d}.png"
        frames_meta[frame_key] = {
            "frame": {"x": x_off, "y": y_off, "w": sw, "h": sh},
            "rotated": False,
            "trimmed": False,
            "spriteSourceSize": {"x": 0, "y": 0, "w": sw, "h": sh},
            "sourceSize": {"w": sw, "h": sh},
            "duration": frame.duration_ms,
        }

    assert first_composite is not None

    semantic_meta: List[Dict[str, object]] = []
    px_layer_lookup: Dict[Tuple[int, int], str] = {}
    if len(doc.layers) == 1:
        sem_layers, px_layer_lookup = decompose_semantic_layers(first_composite)
        for sname, simg in sem_layers.items():
            fname = f"layer_{sname}.png"
            simg.resize((sw, sh), NEAREST_RESAMPLE).save(out_dir / fname)
            semantic_meta.append(
                {
                    "name": sname,
                    "file": f"branding/{fname}",
                    "role": (
                        "blink"
                        if sname == "olhos_blink"
                        else "rigged_semantic_layer"
                    ),
                }
            )

        # Auto-checagem matemática: camadas visíveis recompostas preservam todos os pixels do mascote
        recomposed = Image.new("RGBA", (doc.width, doc.height), (0, 0, 0, 0))
        for order_name in ("sombra", "corpo_cabeca", "cachecol", "olhos", "bone"):
            if order_name in sem_layers:
                recomposed = Image.alpha_composite(recomposed, sem_layers[order_name])
        src_px = first_composite.load()
        rec_px = recomposed.load()
        missing = [
            (x, y)
            for y in range(doc.height)
            for x in range(doc.width)
            if src_px[x, y][3] > 0 and rec_px[x, y][3] == 0
        ]
        if missing:
            raise AssertionError(
                f"Decomposição semântica perdeu {len(missing)} pixels: {missing[:5]}"
            )

    sheet_path = out_dir / "bear_spritesheet.png"
    sheet_json_path = out_dir / "bear_spritesheet.json"
    sheet.save(sheet_path)

    try:
        rel_source = str(ase_path.resolve().relative_to(Path(__file__).resolve().parent.parent))
    except ValueError:
        rel_source = ase_path.name

    spritesheet_json = {
        "frames": frames_meta,
        "meta": {
            "app": "https://www.aseprite.org/",
            "exporter": "export_aseprite_mascot.py",
            "sourceFile": rel_source,
            "image": "bear_spritesheet.png",
            "format": "RGBA8888",
            "canvasSize": {"w": doc.width, "h": doc.height},
            "size": {"w": sheet.width, "h": sheet.height},
            "frameSize": {"w": sw, "h": sh},
            "scale": str(scale),
            "bpp": doc.bpp,
            "frameTags": [
                {
                    "name": t.name,
                    "from": t.from_frame,
                    "to": t.to_frame,
                    "direction": t.direction,
                    "repeat": str(t.repeat) if t.repeat else "",
                    "color": t.color_hex,
                }
                for t in doc.tags
            ],
            "layers": exported_layers,
            "semanticLayers": semantic_meta,
        },
    }
    sheet_json_path.write_text(
        json.dumps(spritesheet_json, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Gera grade de pixels reais para materialização / teletransporte pixel a pixel no Remotion
    first_px = first_composite.load()
    pixels: List[Dict[str, object]] = []
    palette_seen: Dict[str, int] = {}
    min_x, min_y = doc.width, doc.height
    max_x, max_y = -1, -1

    for y in range(doc.height):
        for x in range(doc.width):
            r, g, b, a = first_px[x, y]
            if a == 0:
                continue
            min_x = min(min_x, x)
            min_y = min(min_y, y)
            max_x = max(max_x, x)
            max_y = max(max_y, y)
            hex_c = rgba_to_hex((r, g, b, a))
            palette_seen[hex_c] = palette_seen.get(hex_c, 0) + 1
            pixels.append(
                {
                    "x": x,
                    "y": y,
                    "color": hex_c,
                    "alpha": round(a / 255.0, 3),
                    "layer": px_layer_lookup.get((x, y), doc.layers[0].slug if doc.layers else "main"),
                }
            )

    mascot_pixels = {
        "source": ase_path.name,
        "width": doc.width,
        "height": doc.height,
        "totalPixels": len(pixels),
        "bbox": {"minX": min_x, "minY": min_y, "maxX": max_x, "maxY": max_y},
        "palette": [c for c, _ in sorted(palette_seen.items(), key=lambda kv: -kv[1])],
        "pixels": pixels,
    }
    pixels_json_path.write_text(
        json.dumps(mascot_pixels, separators=(",", ":"), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return {
        "doc": doc,
        "sheet_path": sheet_path,
        "sheet_json_path": sheet_json_path,
        "pixels_json_path": pixels_json_path,
        "exported_layers": exported_layers,
        "semantic_meta": semantic_meta,
        "pixel_count": len(pixels),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspeciona .aseprite e exporta spritesheet/layers para Remotion."
    )
    parser.add_argument("--input", type=Path, default=None, help="Caminho para .aseprite/.ase")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--pixels-json", type=Path, default=DEFAULT_PIXELS_JSON)
    parser.add_argument("--scale", type=int, default=10, help="Fator inteiro Nearest Neighbor")
    args = parser.parse_args()

    ase_bin = find_aseprite_binary()
    print(f"[Aseprite CLI] {ase_bin if ase_bin else 'Não instalado -> usando parser binário nativo'}")

    ase_path = find_mascot_aseprite_file(args.input)
    res = export_assets(ase_path, args.out_dir, args.pixels_json, max(1, args.scale))
    doc: AsepriteDocument = res["doc"]  # type: ignore[assignment]

    print(f"\n=== INSPEÇÃO ASEPRITE NATIVO ===")
    print(f"Arquivo : {doc.path}")
    print(f"Canvas  : {doc.width}x{doc.height} px ({doc.bpp} bpp)")
    print(f"Frames  : {len(doc.frames)} ({[f.duration_ms for f in doc.frames]} ms)")
    print(f"Tags    : {len(doc.tags)} ({[t.name for t in doc.tags]})")
    print(f"Layers  : {len(doc.layers)}")
    for layer in doc.layers:
        print(
            f"  - Layer[{layer.index}]: '{layer.name}' | visible={layer.visible} "
            f"| opacity={layer.opacity} | type={layer.layer_type}"
        )

    if res["semantic_meta"]:
        print("\n=== CAMADAS EXTRAÍDAS PARA ANIMAÇÃO 16-BIT (DECOMPOSIÇÃO EXATA) ===")
        for item in res["semantic_meta"]:  # type: ignore[attr-defined]
            print(f"  - {item['name']}: {item['file']}")

    print("\n=== ARQUIVOS GERADOS ===")
    print(f"  Spritesheet PNG : {res['sheet_path']}")
    print(f"  Spritesheet JSON: {res['sheet_json_path']}")
    print(f"  Mascot Pixels   : {res['pixels_json_path']} ({res['pixel_count']} pixels)")


if __name__ == "__main__":
    main()
