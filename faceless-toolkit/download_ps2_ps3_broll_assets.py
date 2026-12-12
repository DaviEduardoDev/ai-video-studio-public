#!/usr/bin/env python3
"""Pipeline de preparação de B-rolls únicos (sem repetição), docs, retratos e fotos históricas para o Ep. 07."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
CONDA_BIN = str(REPO_ROOT / "manim-studio/.conda-env/bin")
if Path(CONDA_BIN).is_dir():
    os.environ["PATH"] = CONDA_BIN + ":" + os.environ.get("PATH", "")

FFMPEG_BIN = f"{CONDA_BIN}/ffmpeg" if (Path(CONDA_BIN) / "ffmpeg").exists() else "ffmpeg"
FFPROBE_BIN = f"{CONDA_BIN}/ffprobe" if (Path(CONDA_BIN) / "ffprobe").exists() else "ffprobe"

SRC_VID_DIR = Path("/tmp/ps2_ps3_sources/videos")
PORTRAITS_VERIFIED_DIR = Path("/tmp/ps2_ps3_sources/portraits_verified")
COMMONS_DIR = Path("/tmp/ps2_ps3_sources/commons")
PLATES_REAL_DIR = REPO_ROOT / "bear-pixel-br/plates/ps2_ps3_real"
GTA_SA_BROLL_DIR = REPO_ROOT / "remotion-studio/public/broll/gta_sa_ps2"
GTA5_BROLL_DIR = REPO_ROOT / "remotion-studio/public/broll/gta5_ps3"

OUT_DIR = REPO_ROOT / "remotion-studio/public/broll/ps2_ps3"
MANIFEST_PATH = REPO_ROOT / "faceless-toolkit/recordings/ps2_ps3/ps2_ps3_broll_manifest.json"
QA_DOCS_PORTRAITS_PATH = Path("/tmp/ps2_ps3_docs_portraits_qa.jpg")

USED_INTERVALS: Dict[str, List[Tuple[float, float]]] = {}


def _find_source(vid: str) -> Path:
    """Localiza o arquivo de vídeo baixado ignorando parciais .part."""
    matches = sorted(
        p for p in SRC_VID_DIR.glob(f"{vid}.*")
        if not p.name.endswith(".part") and p.suffix.lower() in (".mp4", ".webm", ".mkv", ".mov")
    )
    if not matches:
        raise FileNotFoundError(f"Fonte de vídeo não encontrada em {SRC_VID_DIR}: {vid}")
    return matches[0]


def _probe_video(path: Path) -> Dict[str, Any]:
    """Lê metadados técnicos via ffprobe (duração, resolução, fps, codec)."""
    raw = subprocess.check_output([
        FFPROBE_BIN, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt",
        "-show_entries", "format=duration",
        "-of", "json", str(path),
    ]).decode("utf-8")
    data = json.loads(raw)
    st = data["streams"][0]
    num, _, den = (st.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / max(1.0, float(den or 1.0))
    return {
        "codec": st["codec_name"],
        "width": int(st["width"]),
        "height": int(st["height"]),
        "fps": round(fps, 3),
        "pix_fmt": st.get("pix_fmt"),
        "duration": round(float(data["format"]["duration"]), 2),
        "bytes": path.stat().st_size,
    }


def _register_interval(vid: str, ss: float, dur: float, label: str) -> None:
    """Garante que nenhum intervalo temporal (vid, ss..ss+dur) se repita em dois cortes diferentes."""
    s0, s1 = float(ss), float(ss + dur)
    for e0, e1 in USED_INTERVALS.get(vid, []):
        if min(s1, e1) - max(s0, e0) > 0.25:
            raise ValueError(
                f"Sobreposição proibida em {label}: {vid} [{s0:.2f}, {s1:.2f}] colide com [{e0:.2f}, {e1:.2f}]"
            )
    USED_INTERVALS.setdefault(vid, []).append((s0, s1))


def _build_vf(crop_expr: Optional[str] = None, scale_1080: bool = True) -> str:
    """Constrói filtro padrão 1920x1080 30fps yuv420p com crop opcional antes da escala."""
    parts: List[str] = []
    if crop_expr:
        parts.append(crop_expr)
    if scale_1080:
        parts.append("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080")
    parts.append("fps=30,setsar=1,format=yuv420p")
    return ",".join(parts)


def _cut_video(
    dst: Path,
    vid: str,
    ss: float,
    dur: float,
    crop_expr: Optional[str] = None,
    crf: int = 18,
    extra_vf: Optional[str] = None,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Corta trecho único de um vídeo fonte para MP4 1920x1080 30fps mudo (+faststart)."""
    _register_interval(vid, ss, dur, dst.name)
    if dst.exists() and dst.stat().st_size > 10_000 and not overwrite:
        info = _probe_video(dst)
        return {"filename": dst.name, "sources": [{"vid": vid, "ss": ss, "dur": dur}], **info}
    src = _find_source(vid)
    src_dur = _probe_video(src)["duration"]
    if ss + dur > src_dur - 0.15:
        raise ValueError(f"Corte fora dos limites em {dst.name}: {vid} [{ss}+{dur}] > {src_dur}")
    vf = _build_vf(crop_expr=crop_expr)
    if extra_vf:
        vf = f"{crop_expr + ',' if crop_expr else ''}{extra_vf},{_build_vf(None)}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        FFMPEG_BIN, "-y", "-v", "error",
        "-ss", f"{ss:.2f}", "-t", f"{dur:.2f}", "-i", str(src),
        "-vf", vf,
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-movflags", "+faststart",
        str(dst),
    ], check=True)
    info = _probe_video(dst)
    print(f"🎬 {dst.name} <- {vid}@{ss:.1f}s+{dur:.1f}s | {info['width']}x{info['height']} {info['duration']:.2f}s")
    return {"filename": dst.name, "sources": [{"vid": vid, "ss": ss, "dur": dur}], **info}


def _concat_video(
    dst: Path,
    segments: List[Tuple[str, float, float, Optional[str]]],
    crf: int = 18,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Concatena múltiplos segmentos únicos sem sobreposição em um único MP4 1920x1080 30fps."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    for idx, (vid, ss, dur, _crop) in enumerate(segments):
        _register_interval(vid, ss, dur, f"{dst.name}#seg{idx}")
    if dst.exists() and dst.stat().st_size > 10_000 and not overwrite:
        info = _probe_video(dst)
        used_srcs = [{"vid": v, "ss": s, "dur": d} for v, s, d, _ in segments]
        return {"filename": dst.name, "sources": used_srcs, **info}
    with tempfile.TemporaryDirectory(prefix="ps2_ps3_cat_") as td:
        tmp = Path(td)
        seg_files: List[Path] = []
        used_srcs: List[Dict[str, Any]] = []
        for idx, (vid, ss, dur, crop_expr) in enumerate(segments):
            src = _find_source(vid)
            src_dur = _probe_video(src)["duration"]
            if ss + dur > src_dur - 0.15:
                raise ValueError(f"Segmento fora dos limites {dst.name}: {vid} [{ss}+{dur}] > {src_dur}")
            seg_out = tmp / f"seg_{idx:02d}.mp4"
            subprocess.run([
                FFMPEG_BIN, "-y", "-v", "error",
                "-ss", f"{ss:.2f}", "-t", f"{dur:.2f}", "-i", str(src),
                "-vf", _build_vf(crop_expr=crop_expr),
                "-an", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                str(seg_out),
            ], check=True)
            seg_files.append(seg_out)
            used_srcs.append({"vid": vid, "ss": ss, "dur": dur})
        concat_txt = tmp / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="utf-8")
        subprocess.run([
            FFMPEG_BIN, "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:v", "copy", "-movflags", "+faststart", str(dst),
        ], check=True)
    info = _probe_video(dst)
    src_desc = ", ".join(f"{s['vid']}@{s['ss']:.0f}s+{s['dur']:.0f}s" for s in used_srcs)
    print(f"🎬 {dst.name} <- [{src_desc}] | dur={info['duration']:.2f}s")
    return {"filename": dst.name, "sources": used_srcs, **info}


def _make_blur_backdrop(
    dst: Path,
    left_src: Path,
    right_src: Optional[Path] = None,
    blur_radius: float = 16.0,
    brightness: float = 0.42,
    tint_rgb: Tuple[int, int, int] = (8, 16, 28),
    tint_alpha: float = 0.28,
) -> Dict[str, Any]:
    """Cria backdrop 1920x1080 escuro e desfocado a partir de placas reais/hardware."""
    W, H = 1920, 1080
    def _fit_cover(path: Path, tw: int, th: int) -> Image.Image:
        im = Image.open(path).convert("RGB")
        scale = max(tw / im.width, th / im.height)
        nw, nh = int(round(im.width * scale)), int(round(im.height * scale))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        x0, y0 = (nw - tw) // 2, (nh - th) // 2
        return im.crop((x0, y0, x0 + tw, y0 + th))

    if right_src is not None:
        canvas = Image.new("RGB", (W, H))
        canvas.paste(_fit_cover(left_src, W // 2, H), (0, 0))
        canvas.paste(_fit_cover(right_src, W // 2, H), (W // 2, 0))
    else:
        canvas = _fit_cover(left_src, W, H)

    canvas = canvas.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    canvas = ImageEnhance.Brightness(canvas).enhance(brightness)
    tint = Image.new("RGB", (W, H), tint_rgb)
    canvas = Image.blend(canvas, tint, tint_alpha)
    dst.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dst, "JPEG", quality=92)
    print(f"🖼️  Blur backdrop: {dst.name}")
    return {"filename": dst.name, "width": W, "height": H, "type": "blur_backdrop"}


def build_docs_and_images() -> Dict[str, Any]:
    """Extrai documentários únicos, copia retratos verificados, hardware e gera backdrops blur."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    docs_meta: List[Dict[str, Any]] = []
    images_meta: List[Dict[str, Any]] = []

    # 1) Documentários e bastidores (sem sobreposição)
    doc_specs: List[Tuple[str, List[Tuple[str, float, float, Optional[str]]]]] = [
        (
            "doc_team_silent_sh3_making_of.mp4",
            [
                ("KiH4wOkSzGs", 213.0, 7.0, "crop=in_w*0.88:in_h*0.78:in_w*0.06:0"),  # Masahiro Ito desenhando criatura
                ("KiH4wOkSzGs", 128.0, 6.0, "crop=in_w*0.86:in_h*0.74:in_w*0.07:0"),  # Hiroyuki Owaku falando
                ("KiH4wOkSzGs", 352.0, 6.5, "crop=in_w*0.86:in_h*0.78:in_w*0.07:0"),  # Shingo Yuri desenhando Heather
            ],
        ),
        (
            "doc_team_silent_mocap_and_crt.mp4",
            [
                ("KiH4wOkSzGs", 274.0, 6.0, "crop=in_w*0.88:in_h*0.82:in_w*0.06:0"),  # Sony Trinitron debug Otherworld
                ("KiH4wOkSzGs", 736.0, 7.0, "crop=in_w*0.88:in_h*0.78:in_w*0.06:0"),  # Captura de movimento Konami 2003
                ("KiH4wOkSzGs", 928.0, 6.0, "crop=in_w*0.88:in_h*0.78:in_w*0.06:0"),  # Akira Yamaoka no estúdio de som
            ],
        ),
        (
            "doc_yamauchi_gt4_interview.mp4",
            [
                ("DOcGyfE46XI", 154.0, 6.5, "crop=in_w*0.92:in_h*0.86:in_w*0.04:0"),  # Yamauchi close autódromo 2004
                ("DOcGyfE46XI", 234.0, 7.0, "crop=in_w*0.92:in_h*0.86:in_w*0.04:0"),  # Yamauchi no paddock
                ("DOcGyfE46XI", 307.0, 6.5, "crop=in_w*0.92:in_h*0.86:in_w*0.04:0"),  # Equipe filmando NSX/S2000
            ],
        ),
        (
            "doc_ueda_sotc_making_of.mp4",
            [
                ("0ItJYGilOM4", 175.0, 6.5, None),  # Produtor Team Ico falando
                ("0ItJYGilOM4", 212.0, 7.0, None),  # Fumito Ueda em 2005
                ("0ItJYGilOM4", 280.0, 7.0, None),  # Teste mundo aberto 2005
            ],
        ),
        (
            "doc_criterion_black_bts.mp4",
            [
                ("UZA02C5AT8I", 118.0, 6.0, "crop=in_w*0.82:in_h*0.78:in_w*0.09:in_h*0.04"),  # Studio Criterion mural Black
                ("UZA02C5AT8I", 260.0, 6.5, "crop=in_w*0.82:in_h*0.78:in_w*0.09:in_h*0.04"),  # Devs com armas reais referência
                ("UZA02C5AT8I", 520.0, 7.0, "crop=in_w*0.80:in_h*0.78:in_w*0.10:in_h*0.04"),  # Jeremy Chubb diante dos concept arts
            ],
        ),
        (
            "doc_gow2_santa_monica_making_of.mp4",
            [
                ("Z7ov19OVeSU", 107.0, 5.5, None),                                            # Santa Monica estúdio 2007
                ("Z7ov19OVeSU", 292.0, 6.0, "crop=in_w*0.88:in_h*0.76:in_w*0.06:in_h*0.02"),  # Tim Moss falando (sem tarja)
                ("KU42gyPCoEA", 197.0, 6.0, "crop=in_w*0.88:in_h*0.80:in_w*0.06:in_h*0.02"),  # Cory Barlog estúdio 2007
                ("Z7ov19OVeSU", 196.0, 5.5, None),                                            # Monitor DV IN testando GoW II
            ],
        ),
        (
            "doc_akihiko_yoshida_ff12.mp4",
            [
                ("weIF8rN6crA", 228.0, 7.0, "crop=in_w*0.78:in_h*0.70:in_w*0.14:in_h*0.02"),
            ],
        ),
    ]
    for fname, segs in doc_specs:
        docs_meta.append(_concat_video(OUT_DIR / fname, segs))

    # 2) Retratos verificados e imagem do disco de Black
    for src in sorted(PORTRAITS_VERIFIED_DIR.glob("*.jpg")):
        dst = OUT_DIR / src.name
        shutil.copy2(src, dst)
        with Image.open(dst) as im:
            images_meta.append({"filename": dst.name, "width": im.width, "height": im.height, "type": "verified_portrait_or_archival"})

    # 3) Fotos de hardware e arquivos históricos (Wikimedia Commons + assets locais PS2/PS3)
    hardware_copy: List[Tuple[str, Path]] = [
        ("arch_ps2_emotion_engine_chip.jpg", COMMONS_DIR / "arch_ps2_emotion_engine_chip.jpg"),
        ("arch_ps2_architecture_diagram.png", COMMONS_DIR / "arch_ps2_architecture_diagram.png"),
        ("arch_ps2_slim_motherboard.png", COMMONS_DIR / "arch_ps2_slim_motherboard.png"),
        ("arch_ps2_component_cable.jpg", COMMONS_DIR / "arch_ps2_component_cable.jpg"),
        ("arch_ps2_memory_card_8mb.jpg", COMMONS_DIR / "arch_ps2_memory_card_8mb.jpg"),
        ("arch_ps2_dvd_disc.jpg", COMMONS_DIR / "arch_ps2_dvd_disc.jpg"),
        ("arch_ps3_fat_console.jpg", COMMONS_DIR / "arch_ps3_fat_console.jpg"),
        ("arch_ps3_cell_broadband_engine.jpg", COMMONS_DIR / "arch_ps3_cell_broadband_engine.jpg"),
        ("arch_ps3_rsx_chip.jpg", COMMONS_DIR / "arch_ps3_rsx_chip.jpg"),
        ("arch_sony_trinitron_crt.jpg", COMMONS_DIR / "arch_sony_trinitron_crt.jpg"),
        ("arch_trinitron_crt_screen.jpg", COMMONS_DIR / "arch_trinitron_crt_screen.jpg"),
        ("arch_ps2_fat_console.jpg", GTA_SA_BROLL_DIR / "ps2_fat_console.jpg"),
        ("arch_ps2_fat_vertical_set.jpg", GTA_SA_BROLL_DIR / "ps2_fat_console_vertical_set.jpg"),
        ("arch_ps2_motherboard_top.jpg", GTA_SA_BROLL_DIR / "ps2_motherboard_top.jpg"),
        ("arch_ps2_tool_devkit.jpg", GTA_SA_BROLL_DIR / "ps2_tool_devkit_archive.jpg"),
        ("arch_ps3_parts_internal.jpg", GTA5_BROLL_DIR / "arch_ps3_parts_internal.jpg"),
        ("arch_sh3_boxart.png", PLATES_REAL_DIR / "sh3_boxart.png"),
        ("arch_gt4_cover.jpg", PLATES_REAL_DIR / "gt4_cover.jpg"),
        ("arch_gt4_ford_gt05.jpg", PLATES_REAL_DIR / "gt4_ford_gt05.jpg"),
        ("arch_sotc_pal_cover.jpg", PLATES_REAL_DIR / "sotc_pal_cover.jpg"),
        ("arch_gow2_ps2_cover.jpg", Path("/tmp/ps2_ps3_sources/candidates/gow2_480p_1.jpg")),
        ("bear_pixel_br_official_logo_retro.png", GTA_SA_BROLL_DIR / "bear_pixel_br_official_logo_retro.png"),
    ]
    for dst_name, src_p in hardware_copy:
        if not src_p.exists():
            print(f"⚠️ Ausente opcional: {src_p}")
            continue
        dst = OUT_DIR / dst_name
        shutil.copy2(src_p, dst)
        with Image.open(dst) as im:
            images_meta.append({"filename": dst.name, "width": im.width, "height": im.height, "type": "archival_hardware"})

    # 4) Backdrops blur 1920x1080 do roteiro (03_, 04_, 11_)
    images_meta.append(_make_blur_backdrop(
        OUT_DIR / "03_b1_intervention_1_ps2_48gbs_vs_ps3_20gbs_blur.jpg",
        GTA_SA_BROLL_DIR / "ps2_motherboard_top.jpg",
        COMMONS_DIR / "arch_ps3_cell_broadband_engine.jpg",
        blur_radius=16.0, brightness=0.40, tint_rgb=(8, 18, 36), tint_alpha=0.30,
    ))
    images_meta.append(_make_blur_backdrop(
        OUT_DIR / "04_b1_ps2_ee_gs_motherboard_blur.jpg",
        COMMONS_DIR / "arch_ps2_slim_motherboard.png",
        COMMONS_DIR / "arch_ps2_emotion_engine_chip.jpg",
        blur_radius=14.0, brightness=0.44, tint_rgb=(6, 22, 18), tint_alpha=0.28,
    ))
    images_meta.append(_make_blur_backdrop(
        OUT_DIR / "11_b3_intervention_2_gt4_1080i_edram_blur.jpg",
        PLATES_REAL_DIR / "gt4_ford_gt05.jpg",
        COMMONS_DIR / "arch_ps2_component_cable.jpg",
        blur_radius=16.0, brightness=0.38, tint_rgb=(10, 14, 24), tint_alpha=0.32,
    ))

    # 5) Folha de contato QA de Docs, Retratos e Hardware
    _build_docs_images_qa_sheet()
    return {"docs": docs_meta, "images": images_meta}


def _build_docs_images_qa_sheet() -> None:
    """Gera folha de contato única com quadros médios dos docs + retratos + hardware."""
    cards: List[Tuple[str, Image.Image]] = []
    for dp in sorted(OUT_DIR.glob("doc_*.mp4")):
        dur = _probe_video(dp)["duration"]
        jpg = subprocess.check_output([
            FFMPEG_BIN, "-v", "error", "-ss", f"{dur * 0.48:.2f}", "-i", str(dp),
            "-vframes", "1", "-vf", "scale=320:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
        ])
        from io import BytesIO
        cards.append((f"{dp.name[:30]} ({dur:.1f}s)", Image.open(BytesIO(jpg)).convert("RGB")))

    for p in sorted(OUT_DIR.glob("*.*")):
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        with Image.open(p) as raw:
            im = raw.convert("RGB")
            sz = raw.size
        im.thumbnail((320, 180))
        cards.append((f"{p.name[:30]} ({sz[0]}x{sz[1]})", im))

    cols, cw, ch = 5, 340, 220
    rows = max(1, (len(cards) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cw, rows * ch), (16, 18, 22))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, im) in enumerate(cards):
        r, c = divmod(idx, cols)
        x, y = c * cw, r * ch
        sheet.paste(im, (x + (cw - im.width) // 2, y + 8))
        draw.rectangle([x + 4, y + ch - 24, x + cw - 4, y + ch - 2], fill=(0, 0, 0))
        draw.text((x + 8, y + ch - 21), label, fill=(180, 255, 190))
    sheet.save(QA_DOCS_PORTRAITS_PATH, "JPEG", quality=88)
    print(f"🖼️  QA sheet salvo: {QA_DOCS_PORTRAITS_PATH} ({len(cards)} cards)")


def build_broll_qa_sheets() -> List[Path]:
    """Gera folhas de contato com quadro inicial, central e final de todos os B-rolls MP4 numerados."""
    from io import BytesIO
    mp4s = sorted(p for p in OUT_DIR.glob("[0-9][0-9]_*.mp4"))
    out_paths: List[Path] = []
    batch_size = 20
    for b_idx in range(0, len(mp4s), batch_size):
        chunk = mp4s[b_idx : b_idx + batch_size]
        cw, ch = 360, 180
        sheet = Image.new("RGB", (3 * cw, len(chunk) * ch), (16, 16, 20))
        draw = ImageDraw.Draw(sheet)
        for row, mp in enumerate(chunk):
            dur = _probe_video(mp)["duration"]
            for col, frac in enumerate((0.12, 0.50, 0.88)):
                t = max(0.15, min(dur - 0.15, dur * frac))
                jpg = subprocess.check_output([
                    FFMPEG_BIN, "-v", "error", "-ss", f"{t:.2f}", "-i", str(mp),
                    "-vframes", "1", "-vf", "scale=348:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
                ])
                im = Image.open(BytesIO(jpg)).convert("RGB")
                x, y = col * cw, row * ch
                sheet.paste(im, (x + 6, y + 6))
                draw.rectangle([x + 6, y + ch - 22, x + cw - 6, y + ch - 2], fill=(0, 0, 0))
                tag = f"{mp.name[:34]} | {t:.1f}/{dur:.1f}s" if col == 0 else f"frame @{int(frac*100)}%"
                draw.text((x + 10, y + ch - 19), tag, fill=(255, 225, 130) if col == 0 else (180, 240, 180))
        p_out = Path(f"/tmp/ps2_ps3_broll_qa_{b_idx // batch_size + 1}.jpg")
        sheet.save(p_out, "JPEG", quality=86)
        out_paths.append(p_out)
        print(f"🖼️  B-Roll QA sheet: {p_out} ({len(chunk)} clips)")
    return out_paths


def _build_broll_specs() -> List[Dict[str, Any]]:
    """Define todos os 64 B-rolls numerados (25 do roteiro + 39 variações únicas sem repetição)."""
    gt_crop = "crop=in_w:in_h*0.76:0:in_h*0.06"
    ngw_clean = "crop=in_w*0.84:in_h*0.84:in_w*0.03:in_h*0.14"
    df_sub = "crop=in_w:in_h*0.90:0:in_h*0.04"
    mpro_clean = "crop=in_w*0.88:in_h*0.86:0:in_h*0.08"

    return [
        # ==================== CUES DO ROTEIRO (01 a 25) ====================
        {"name": "01_b1_ps2_vs_ps3_montage_showcase.mp4", "segs": [
            ("vnk7ztR_BLQ", 26.0, 3.5, None),
            ("Cbqt_XlXRl4", 97.0, 3.5, None),
            ("E8jqqclR-6M", 33.0, 3.5, None),
            ("eBfDRA0ZI-A", 264.0, 4.0, None),
        ]},
        {"name": "02_b1_gt4_and_gow2_teasers.mp4", "segs": [
            ("KZ_hWDWI6vk", 86.0, 6.0, None),
            ("eBfDRA0ZI-A", 394.0, 6.0, None),
        ]},
        # 03_ e 04_ são JPGs blur gerados em build_docs_and_images()
        {"name": "05_b1_crt_scanlines_vs_early_ps3.mp4", "segs": [
            ("9d8ZaHpW-uE", 2.0, 6.0, None),
            ("wjxhTshwwdc", 42.0, 5.5, None),
        ]},
        {"name": "06_b2_sh3_heather_shopping_cafe_closeup.mp4", "segs": [
            ("sE9TgD824K0", 296.0, 6.0, None),
            ("sE9TgD824K0", 391.0, 6.5, None),
        ]},
        {"name": "07_b2_sh3_facial_expressions_and_flashlight.mp4", "segs": [
            ("vnk7ztR_BLQ", 93.0, 5.5, None),
            ("l5hgF4At850", 216.0, 6.5, None),
        ]},
        {"name": "08_b2_sh3_brookhaven_mirror_and_otherworld.mp4", "segs": [
            ("KkaojMC7R4E", 11.0, 8.5, None),
            ("l5hgF4At850", 433.0, 6.0, None),
        ]},
        {"name": "09_b2_sh3_vs_homecoming_and_hd_collection.mp4", "segs": [
            ("pwZU6CT22rQ", 62.0, 5.5, None),
            ("qAC_fBNGBtw", 261.0, 6.5, None),
        ]},
        {"name": "10_b3_gt4_ps2_nurburgring_and_photo_mode.mp4", "segs": [
            ("KZ_hWDWI6vk", 172.0, 6.0, None),
            ("Vh12muElC08", 11.0, 6.0, None),
        ]},
        # 11_ é JPG blur gerado em build_docs_and_images()
        {"name": "12_b3_gt4_heat_haze_real_hardware.mp4", "segs": [
            ("q53VTuKlnBw", 104.0, 6.0, None),
            ("q53VTuKlnBw", 264.0, 6.5, None),
        ]},
        {"name": "13_b3_gt4_ps2_vs_gt5_ps3_standard_cars.mp4", "segs": [
            ("Tuivshwgck0", 11.0, 6.5, gt_crop),
            ("Tuivshwgck0", 57.0, 6.5, gt_crop),
        ]},
        {"name": "14_b4_sotc_sanctuary_exit_pseudo_hdr.mp4", "segs": [
            ("FAQjESB4WOk", 386.0, 6.5, None),
            ("0ItJYGilOM4", 19.0, 6.0, None),
        ]},
        {"name": "15_b4_intervention_3_freeze_punchin_sotc_fur_hdr.mp4", "segs": [
            ("FAQjESB4WOk", 572.0, 9.0, None),
        ]},
        {"name": "16_b4_sotc_ps2_15fps_vs_ps3_hd_and_ps4_remake.mp4", "segs": [
            ("FAQjESB4WOk", 760.0, 5.5, None),
            ("LODbd3sWj5g", 54.5, 5.5, None),
            ("7YHHYthPIc4", 158.0, 5.5, None),
        ]},
        {"name": "17_b5_black_naszran_cemetery_destruction.mp4", "segs": [
            ("LYNPDz9DsTY", 168.0, 6.0, None),
            ("LYNPDz9DsTY", 476.0, 6.5, None),
        ]},
        {"name": "18_b5_black_treneska_godrays_and_reload_dof.mp4", "segs": [
            ("dGDCpS18h-4", 49.0, 5.5, None),
            ("E8jqqclR-6M", 41.0, 5.5, None),
        ]},
        {"name": "19_b5_black_shell_ejection_and_audio_trick.mp4", "segs": [
            ("eiTcLBqPJ6w", 78.0, 6.0, None),
            ("eiTcLBqPJ6w", 234.0, 6.0, None),
        ]},
        {"name": "20_b5_black_vs_resistance_ps3.mp4", "segs": [
            ("eiTcLBqPJ6w", 392.0, 5.0, None),
            ("wjxhTshwwdc", 66.0, 5.5, None),
            ("u64UA5bttKk", 118.0, 5.0, None),
        ]},
        {"name": "21_b6_gow2_colossus_of_rhodes_and_steeds.mp4", "segs": [
            ("eBfDRA0ZI-A", 4.0, 6.5, None),
            ("HjUm8oVig4Q", 264.0, 6.5, ngw_clean),
        ]},
        {"name": "22_b6_gow2_purple_code_640x448p.mp4", "segs": [
            ("Z7ov19OVeSU", 243.0, 5.5, None),
            ("eBfDRA0ZI-A", 654.0, 6.5, None),
        ]},
        {"name": "23_b6_intervention_4_split_gow2_ps2_vs_ps3_collection.mp4", "segs": [
            ("ogzfcYWsjoI", 98.0, 10.5, None),
        ]},
        {"name": "24_b6_honorable_mentions_mgs3_vp2_ff12_ghosthunter.mp4", "segs": [
            ("poEqykRrxDk", 54.0, 4.0, None),
            ("sv5eOnXeG7s", 141.0, 4.0, None),
            ("1EmUvuf20Ao", 80.0, 4.0, None),
            ("bQvkjX74dew", 125.0, 4.5, "crop=in_w*0.72:in_h*0.92:in_w*0.14:in_h*0.04"),
        ]},
        # 25_ é copiado diretamente do template CTA Bear Pixel BR Ep.05

        # ==================== B-ROLLS EXTRAS ÚNICOS (26 a 64) ====================
        # Parte 1: PS2 Boot, Hardware Paradox, CRT & Início da Era PS3
        {"name": "26_b1_ps2_startup_orb_towers_boot.mp4", "segs": [("dcCwDVX_ZtY", 2.0, 5.6, None)]},
        {"name": "27_b1_ps2_memory_pillars_boot_alt.mp4", "segs": [("y9Ln-qyvX_I", 3.0, 4.8, None)]},
        {"name": "28_b1_gt4_crt_trinitron_scanlines_2.mp4", "segs": [("9d8ZaHpW-uE", 8.5, 6.0, None)]},
        {"name": "29_b1_resistance_ps3_launch_street.mp4", "segs": [("wjxhTshwwdc", 52.0, 6.5, None)]},
        {"name": "30_b1_heavenly_sword_ps3_snow_bridge.mp4", "segs": [("i1y05OLbAAY", 200.0, 7.0, None)]},
        {"name": "31_b1_heavenly_sword_ps3_horde_battle.mp4", "segs": [("i1y05OLbAAY", 494.0, 7.0, None)]},

        # Parte 2: Silent Hill 3 - Expressões, Lanterna, Mirror Room & Falhas PS3
        {"name": "32_b2_sh3_e3_trailer_heather_night.mp4", "segs": [("8hPbbbbvN0o", 130.0, 6.5, None)]},
        {"name": "33_b2_sh3_e3_trailer_car_douglas.mp4", "segs": [("8hPbbbbvN0o", 260.0, 7.0, None)]},
        {"name": "34_b2_sh3_heather_amusement_neon.mp4", "segs": [("sE9TgD824K0", 107.0, 7.5, None)]},
        {"name": "35_b2_sh3_heather_diner_awakening.mp4", "segs": [("vnk7ztR_BLQ", 116.0, 7.5, None)]},
        {"name": "36_b2_sh3_corridor_otherworld_rust.mp4", "segs": [("sE9TgD824K0", 488.0, 7.0, None)]},
        {"name": "37_b2_sh3_hd_collection_fog_loss_ps3.mp4", "segs": [("qAC_fBNGBtw", 428.0, 7.5, None)]},
        {"name": "38_b2_sh_homecoming_ps3_corridor.mp4", "segs": [("pwZU6CT22rQ", 266.0, 7.0, None)]},

        # Parte 3: Gran Turismo 4 - 1080i, eDRAM 4MB, Heat Haze & GT5
        {"name": "39_b3_gt4_nurburgring_pack_chase.mp4", "segs": [("KZ_hWDWI6vk", 256.0, 7.5, None)]},
        {"name": "40_b3_gt4_nurburgring_karussell_trees.mp4", "segs": [("KZ_hWDWI6vk", 440.0, 7.5, None)]},
        {"name": "41_b3_gt4_1080i_vs_480p_vs_480i_split.mp4", "segs": [("UfAq7TDVG0g", 81.0, 7.5, None)]},
        {"name": "42_b3_gt4_real_ps2_component_rally.mp4", "segs": [("UfAq7TDVG0g", 114.0, 7.5, None)]},
        {"name": "43_b3_gt4_real_hw_skyline_nurb.mp4", "segs": [("N6uRUTD4NZU", 256.0, 7.5, None)]},
        {"name": "44_b3_gt4_real_hw_trial_mountain_tunnel.mp4", "segs": [("N6uRUTD4NZU", 500.0, 7.5, None)]},
        {"name": "45_b3_gt4_real_hw_night_cobbled_street.mp4", "segs": [("N6uRUTD4NZU", 745.0, 7.5, None)]},
        {"name": "46_b3_gt4_photo_mode_venice_lasvegas.mp4", "segs": [("Vh12muElC08", 35.0, 7.5, None)]},
        {"name": "47_b3_gt4_vs_gt5_tunnel_lighting.mp4", "segs": [("Tuivshwgck0", 25.0, 7.5, gt_crop)]},

        # Parte 4: Shadow of the Colossus - Pseudo-HDR, Pelos, 15fps DF, PS4 Remake
        {"name": "48_b4_sotc_agro_gallop_forbidden_lands.mp4", "segs": [("Cbqt_XlXRl4", 101.5, 7.0, None)]},
        {"name": "49_b4_sotc_colossus_climb_fur_action.mp4", "segs": [("Cbqt_XlXRl4", 114.0, 7.5, None)]},
        {"name": "50_b4_sotc_df_framerate_drop_graph.mp4", "segs": [("FAQjESB4WOk", 948.0, 7.5, None)]},
        {"name": "51_b4_sotc_ps2_vs_ps4_gaius_split.mp4", "segs": [("V4qmsrIX7IY", 10.0, 7.5, None)]},
        {"name": "52_b4_sotc_ps2_vs_ps4_wipe_comparison.mp4", "segs": [("LODbd3sWj5g", 80.5, 5.5, None)]},
        {"name": "53_b4_sotc_ps4_remake_bluepoint_battle.mp4", "segs": [("7YHHYthPIc4", 244.0, 7.0, None)]},

        # Parte 5: Black - Pré-fratura, DOF Recarga, Shell Ejection & BF PS3
        {"name": "54_b5_black_naszran_sniper_stone_cover.mp4", "segs": [("LYNPDz9DsTY", 322.0, 7.5, None)]},
        {"name": "55_b5_black_weapon_dof_inspect_golden.mp4", "segs": [("E8jqqclR-6M", 2.0, 7.5, None)]},
        {"name": "56_b5_black_treneska_night_sparks.mp4", "segs": [("dGDCpS18h-4", 144.0, 7.5, None)]},
        {"name": "57_b5_black_bridge_concrete_destruction.mp4", "segs": [("eiTcLBqPJ6w", 156.0, 7.5, None)]},
        {"name": "58_b5_battlefield_ps3_rpg_wall_breach.mp4", "segs": [("u64UA5bttKk", 40.0, 7.5, None)]},

        # Parte 6: God of War II + 4 Menções Honrosas
        {"name": "59_b6_gow2_colossus_hand_and_blade.mp4", "segs": [("eBfDRA0ZI-A", 132.0, 7.5, None)]},
        {"name": "60_b6_gow2_colossus_interior_scaffolding.mp4", "segs": [("eBfDRA0ZI-A", 524.0, 7.5, None)]},
        {"name": "61_b6_gow2_ps2_vs_ps3_fps_telemetry.mp4", "segs": [("ogzfcYWsjoI", 35.0, 7.5, None)]},
        {"name": "62_b6_gow2_ps2_vs_vita_vs_ps3_trio.mp4", "segs": [("kCmE04zYBDk", 271.0, 7.5, None)]},
        {"name": "63_b6_gow2_ps2_clean_anisotropic_scene.mp4", "segs": [("Av_Dz3A_NDY", 446.0, 7.5, mpro_clean)]},
        {"name": "64_b6_mgs3_df_jungle_rain_60fps_drop.mp4", "segs": [("poEqykRrxDk", 107.0, 7.5, None)]},
        {"name": "65_b6_mgs3_df_the_boss_closeup.mp4", "segs": [("poEqykRrxDk", 214.0, 7.5, None)]},
        {"name": "66_b6_vp2_silmeria_soul_crush_1080i.mp4", "segs": [("sv5eOnXeG7s", 210.0, 7.0, None)]},
        {"name": "67_b6_ff12_ps2_vs_zodiac_age_split.mp4", "segs": [("1EmUvuf20Ao", 164.0, 6.5, df_sub)]},
        {"name": "68_b6_ghosthunter_ps2_spectral_lights.mp4", "segs": [("bQvkjX74dew", 155.0, 7.5, "crop=in_w*0.72:in_h*0.92:in_w*0.14:in_h*0.04")]},
        {"name": "69_b3_gt5_ps3_ford_gt05_standard.mp4", "segs": [("jMFtsZTyip0", 12.0, 7.0, "crop=in_w*0.92:in_h*0.90:in_w*0.02:in_h*0.02")]},
    ]


def build_brolls() -> List[Dict[str, Any]]:
    """Corta e concatena todos os B-rolls numerados sem repetição de trechos + copia CTA."""
    meta: List[Dict[str, Any]] = []
    for item in _build_broll_specs():
        dst = OUT_DIR / item["name"]
        segs = item["segs"]
        if len(segs) == 1:
            vid, ss, dur, crop = segs[0]
            meta.append(_cut_video(dst, vid, ss, dur, crop_expr=crop))
        else:
            meta.append(_concat_video(dst, segs))

    # 25_ CTA Bear Pixel BR (reuso do clip padronizado do canal)
    cta_src = GTA5_BROLL_DIR / "25_b6_bear_pixel_cta_and_gta_sa_ps2_preview.mp4"
    cta_dst = OUT_DIR / "25_b6_bear_pixel_cta_and_gta_sa_ps2_preview.mp4"
    if cta_src.exists():
        shutil.copy2(cta_src, cta_dst)
        info = _probe_video(cta_dst)
        print(f"🎬 {cta_dst.name} <- copiado de gta5_ps3 | {info['width']}x{info['height']} {info['duration']:.2f}s")
        meta.append({"filename": cta_dst.name, "sources": [{"copy": str(cta_src.relative_to(REPO_ROOT))}], **info})
    return meta


DIAGRAM_SPECS: List[Tuple[str, str, str]] = [
    ("hf_diagram_ps2_bandwidth_bus.mp4", "PS2PS3BusBandwidthDiagram", "B1: PS2 48,0 GB/s (2.560-bit on-die) vs PS3 20,8 GB/s (128-bit externo)"),
    ("hf_diagram_gt4_edram_1080i.mp4", "GT4Edram1080iFoldingDiagram", "B3: GT4 1080i — estouro 7,91 MB -> 576x960 16-bit (1,58 MB) + 2,42 MB livres"),
    ("hf_diagram_sotc_hdr_fur_layers.mp4", "SotCPseudoHDRFurPipeline", "B4: Shadow of the Colossus — Pseudo-HDR 64x64 (9 etapas) + 5 Fur Shells na VU1"),
    ("hf_diagram_gow2_ps2_vs_ps3_collection.mp4", "GoW2Split480pVs720pShowcase", "B6: God of War II — comparativo limpo lado a lado PS2 (2007) vs PS3 (2009) sem diagrama"),
]


def collect_diagrams() -> List[Dict[str, Any]]:
    """Audita os diagramas técnicos animados renderizados pelo Remotion para o manifesto."""
    entries: List[Dict[str, Any]] = []
    for fname, comp_id, desc in DIAGRAM_SPECS:
        fpath = OUT_DIR / fname
        if not fpath.exists():
            continue
        info = _probe_video(fpath)
        entries.append({
            "file": fname,
            "composition": comp_id,
            "description": desc,
            "renderer": "Remotion (remotion-studio/src/PS2PS3DocVisuals.tsx)",
            **info,
        })
    return entries


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["docs_images", "brolls", "diagrams", "all"], default="docs_images")
    args = parser.parse_args()

    res: Dict[str, Any] = {}
    if args.phase != "all" and MANIFEST_PATH.exists():
        res = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    res.update({"episode": "07_jogos_ps2_parecem_ps3", "out_dir": str(OUT_DIR)})

    if args.phase in ("docs_images", "all"):
        res.update(build_docs_and_images())
    if args.phase in ("brolls", "all"):
        res["brolls"] = build_brolls()
        res["qa_broll_sheets"] = [str(p) for p in build_broll_qa_sheets()]
    if args.phase in ("diagrams", "all"):
        diagrams = collect_diagrams()
        res["diagrams_count"] = len(diagrams)
        res["diagrams"] = diagrams

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"📄 Manifesto atualizado: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
