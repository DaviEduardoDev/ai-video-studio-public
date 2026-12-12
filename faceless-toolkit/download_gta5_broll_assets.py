#!/usr/bin/env python3
"""
download_gta5_broll_assets.py — Gera e refina todos os B-Rolls 1080p 30fps mudo,
clipes de documentário, retratos reais de personalidades e auditoria visual do Ep. #06.

Saída:
  remotion-studio/public/broll/gta5_ps3/
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw

TOOLKIT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOLKIT_DIR.parent
SRC_DIR = Path("/tmp/gta5_sources")
WIKI_DIR = Path("/tmp/gta5_wiki_candidates")
OUT_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "broll" / "gta5_ps3"
EP05_BROLL_SAMPLE = (
    PROJECT_ROOT
    / "remotion-studio"
    / "public"
    / "broll"
    / "gta_sa_ps2"
    / "04_b1_gta_sa_ps2_sunset_highway_orange_los_santos.mp4"
)


def _vf(mode: str) -> str:
    if mode == "overscan12":
        return "scale=2180:1226:force_original_aspect_ratio=increase,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,setsar=1"
    if mode == "overscan":
        return "scale=2074:1166:force_original_aspect_ratio=increase,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,setsar=1"
    return "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1"


def _probe_video(path: Path) -> Dict[str, Any]:
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,width,height,r_frame_rate,pix_fmt:format=duration",
                "-of",
                "json",
                str(path),
            ],
            text=True,
        )
    )
    st = probe["streams"][0]
    dur = float(probe["format"]["duration"])
    return {
        "file": path.name,
        "codec_name": st["codec_name"],
        "width": int(st["width"]),
        "height": int(st["height"]),
        "r_frame_rate": st["r_frame_rate"],
        "pix_fmt": st["pix_fmt"],
        "duration": dur,
    }


def _cut_video(out_name: str, src_name: str, ss: float, dur: float, mode: str) -> Dict[str, Any]:
    src = SRC_DIR / (src_name if src_name.endswith(".mp4") else f"{src_name}.mp4")
    if not src.is_file():
        raise FileNotFoundError(f"Fonte ausente: {src}")
    dst = OUT_DIR / out_name
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{ss:.2f}", "-i", str(src), "-t", f"{dur:.2f}",
            "-an", "-vf", _vf(mode), "-r", "30",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst),
        ],
        check=True,
    )
    info = _probe_video(dst)
    print(f"🎬 {out_name} | src={src.name}@{ss:.1f}s | {info['width']}x{info['height']} {info['r_frame_rate']} | dur={info['duration']:.2f}s")
    return {"source": src.name, "ss": ss, **info}


def _concat_video(out_name: str, parts: List[Tuple[str, float, float, str]]) -> Dict[str, Any]:
    dst = OUT_DIR / out_name
    with tempfile.TemporaryDirectory(prefix="gta5_cat_") as td:
        seg_paths: List[Path] = []
        for idx, (src_name, ss, dur, mode) in enumerate(parts):
            src = SRC_DIR / (src_name if src_name.endswith(".mp4") else f"{src_name}.mp4")
            seg = Path(td) / f"seg_{idx}.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{ss:.2f}", "-i", str(src), "-t", f"{dur:.2f}",
                    "-an", "-vf", _vf(mode), "-r", "30",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "17",
                    "-pix_fmt", "yuv420p", str(seg),
                ],
                check=True,
            )
            seg_paths.append(seg)
        list_file = Path(td) / "concat.txt"
        list_file.write_text("\n".join(f"file '{p}'" for p in seg_paths), encoding="utf-8")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-c", "copy", "-movflags", "+faststart", str(dst),
            ],
            check=True,
        )
    info = _probe_video(dst)
    print(f"🎬 {out_name} (concat) | parts={len(parts)} | {info['width']}x{info['height']} dur={info['duration']:.2f}s")
    return {"source": "concat", "parts": parts, **info}


# 21 vídeos do roteiro base (03, 07, 10 são fotos JPG abaixo; 25 é ponte Ep.05)
SINGLE_VIDEO_SPECS: List[Tuple[str, str, float, float, str]] = [
    ("01_b1_gta5_ps3_los_santos_skyline_aerial.mp4", "fly_pier_D8d4_3.mp4", 26.0, 14.0, "overscan"),
    ("02_b1_gta5_360_popin_pier_glitch_preview.mp4", "v0gPB0gdoOM.mp4", 14.0, 12.0, "pad"),
    ("04_b1_xbox_360_vs_ps3_gta4_comparison.mp4", "BBCQHrHIp8Q.mp4", 858.0, 14.0, "overscan12"),
    ("05_b1_gta5_ps3_highway_sunset_chase.mp4", "TlyyDuXO1DQ.mp4", 120.0, 14.0, "overscan"),
    ("06_b2_gta5_ps3_beach_pier_opening.mp4", "OqAvuAPaCMU.mp4", 15.0, 12.0, "overscan"),
    ("08_b2_gta5_360_missing_pier_ferris_wheel_popin.mp4", "v0gPB0gdoOM.mp4", 34.0, 12.0, "pad"),
    ("09_b2_gta5_ps3_usb_and_psn_warning.mp4", "TlyyDuXO1DQ.mp4", 55.0, 14.0, "pad"),
    ("11_b3_gta5_ps3_cuban800_vinewood_flight.mp4", "fly_day_D8d4_1.mp4", 52.0, 14.0, "overscan"),
    ("12_b3_intervention_2_freeze_punchin_vinewood_lod.mp4", "night_sky_mwg.mp4", 15.0, 14.0, "overscan"),
    ("13_b3_gta5_ps3_jet_high_speed_flight.mp4", "fly_day_D8d4_2.mp4", 18.0, 14.0, "overscan"),
    ("14_b3_gta5_ps3_character_switch_satellite_zoom.mp4", "Yb7i5G0Hywk.mp4", 19.0, 15.0, "overscan"),
    ("15_b4_gta5_ps3_tunnel_exit_hdr_bloom.mp4", "Vh2O2qPLIEA.mp4", 193.5, 14.0, "overscan12"),
    ("16_b4_gta5_ps3_clouds_sun_shadows.mp4", "oBgKB523_RA.mp4", 177.0, 12.0, "pad"),
    ("17_b4_intervention_3_freeze_punchin_reflections.mp4", "TlyyDuXO1DQ.mp4", 156.0, 14.0, "overscan"),
    ("19_b5_gta5_ps3_traffic_clones_and_pedestrians.mp4", "TlyyDuXO1DQ.mp4", 185.0, 14.0, "overscan"),
    ("20_b5_gta5_ps3_oneil_farm_explosion_20fps.mp4", "_fbYyMq4cGU.mp4", 154.0, 14.0, "pad"),
    ("21_b5_intervention_4_split_ps3_vs_360_ground.mp4", "oBgKB523_RA.mp4", 130.0, 13.0, "pad"),
    ("22_b5_gta5_ps3_sharp_sidewalk_victory.mp4", "oBgKB523_RA.mp4", 214.0, 13.0, "pad"),
    ("24_b6_gta5_ps3_night_drive_vinewood_legacy.mp4", "night_drive_rph.mp4", 22.0, 14.0, "overscan"),
]

CONCAT_VIDEO_SPECS: List[Tuple[str, List[Tuple[str, float, float, str]]]] = [
    (
        "18_b4_gta5_ps3_ocean_pool_and_franklin_mirror.mp4",
        [
            ("oBgKB523_RA.mp4", 338.0, 7.0, "pad"),
            ("oBgKB523_RA.mp4", 238.0, 7.0, "pad"),
        ],
    ),
    (
        "23_b6_gta5_ps4_pc_grass_chop_comparison.mp4",
        [
            ("pBkCB1zRIx4.mp4", 18.0, 7.0, "pad"),
            ("pBkCB1zRIx4.mp4", 242.0, 7.0, "pad"),
        ],
    ),
]

IMAGE_SPECS: List[Tuple[str, Path]] = [
    ("03_b1_ps3_fat_motherboard_xdr_gddr3_blur.jpg", WIKI_DIR / "ps3_cell_board.jpg"),
    ("07_b2_intervention_1_dual_streaming_blur.jpg", WIKI_DIR / "ps3_rsx_chip.jpg"),
    ("10_b2_aaron_garbut_rockstar_north_blur.jpg", WIKI_DIR / "rockstar_north_alt1.jpg"),
]


def _copy_ep05_bridge() -> Dict[str, Any]:
    out_name = "25_b6_bear_pixel_cta_and_gta_sa_ps2_preview.mp4"
    dst = OUT_DIR / out_name
    shutil.copy2(EP05_BROLL_SAMPLE, dst)
    info = _probe_video(dst)
    print(f"🎬 {out_name} | copied Ep.05 | {info['width']}x{info['height']} dur={info['duration']:.2f}s")
    return {"source": "ep05_copy", **info}


def _prepare_image(out_name: str, src_path: Path) -> Dict[str, Any]:
    dst = OUT_DIR / out_name
    with Image.open(src_path) as im:
        im = im.convert("RGB")
        im.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
        im.save(dst, format="JPEG", quality=93, optimize=True)
        w, h = im.size
    print(f"🖼️ {out_name} | src={src_path.name} | {w}x{h} ({dst.stat().st_size//1024} KB)")
    return {"file": out_name, "source": src_path.name, "width": w, "height": h}


def _build_documentaries_and_portraits() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    docs: List[Dict[str, Any]] = []
    portraits: List[Dict[str, Any]] = []

    # 1. Alastair MacGregor (GDC 2014)
    docs.append(
        _concat_video(
            "doc_alastair_macgregor_gdc2014.mp4",
            [
                ("EUN1j-3IPW0.mp4", 18.0, 5.0, "pad"),
                ("EUN1j-3IPW0.mp4", 228.0, 7.0, "pad"),
            ],
        )
    )
    tmp_gdc = Path("/tmp/_alastair_full.jpg")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", "230.0", "-i", str(SRC_DIR / "EUN1j-3IPW0.mp4"), "-frames:v", "1", str(tmp_gdc)],
        check=True,
    )
    ala_dst = OUT_DIR / "alastair_macgregor_gdc2014.jpg"
    with Image.open(tmp_gdc) as im:
        # 1920x1080 left podium speaker frame (x=14..518, y=96..820 — preserva topo da cabeça sem cortar)
        crop = im.crop((14, 96, 518, 820)).convert("RGB")
        crop.save(ala_dst, format="JPEG", quality=94)
        portraits.append({"file": ala_dst.name, "person": "Alastair MacGregor (Rockstar North, GDC 2014)", "width": crop.width, "height": crop.height})
    tmp_gdc.unlink(missing_ok=True)
    print(f"🖼️ {ala_dst.name} | GDC 2014 speaker crop saved")

    # 2. Thomas Morgan (Digital Foundry — @CATAFERAL verified solo 76s..88s)
    docs.append(_cut_video("doc_thomas_morgan_digital_foundry.mp4", "df_tom_65YN.mp4", 76.0, 12.0, "pad"))
    tom_dst = OUT_DIR / "thomas_morgan_digital_foundry.jpg"
    tmp_tom = Path("/tmp/_tom_full.jpg")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", "85.0", "-i", str(SRC_DIR / "df_tom_65YN.mp4"), "-frames:v", "1", str(tmp_tom)],
        check=True,
    )
    with Image.open(tmp_tom) as im:
        im = im.convert("RGB")
        im.save(tom_dst, format="JPEG", quality=94)
        portraits.append({"file": tom_dst.name, "person": "Thomas Morgan (Digital Foundry)", "width": im.width, "height": im.height})
    tmp_tom.unlink(missing_ok=True)
    print(f"🖼️ {tom_dst.name} | Digital Foundry 1080p still saved")

    # 3. Record existing reused/downloaded doc assets & portraits
    for doc_fn in ["doc_rockstar_north_studio_archive.mp4"]:
        docs.append(_probe_video(OUT_DIR / doc_fn))
    for fn, person in [
        ("aaron_garbut_rockstar_north.jpg", "Aaron Garbut (Art Director, Rockstar North)"),
        ("rockstar_hd_warning_2013.png", "Rockstar Support (@RockstarSupport 16/09/2013 Official Warning)"),
    ]:
        with Image.open(OUT_DIR / fn) as im:
            portraits.append({"file": fn, "person": person, "width": im.width, "height": im.height})

    return docs, portraits


def _build_qa_sheets(broll_files: List[str]) -> None:
    # 1. B-Roll + Doc clips grid (7x4 = 28 slots)
    all_clips = sorted(broll_files) + ["doc_alastair_macgregor_gdc2014.mp4", "doc_thomas_morgan_digital_foundry.mp4", "doc_rockstar_north_studio_archive.mp4"]
    cols, rows = 7, 4
    cw, ch = 320, 180
    sheet = Image.new("RGB", (cols * cw, rows * ch), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    for idx, fn in enumerate(all_clips[: cols * rows]):
        p = OUT_DIR / fn
        cx, cy = (idx % cols) * cw, (idx // cols) * ch
        if p.suffix.lower() == ".mp4":
            tmp = Path(f"/tmp/_qa_v2_{idx}.jpg")
            dur = float(json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)], text=True))["format"]["duration"])
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{dur * 0.45:.2f}", "-i", str(p), "-frames:v", "1", "-vf", f"scale={cw}:{ch}:force_original_aspect_ratio=decrease,pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2", str(tmp)], check=True)
            im = Image.open(tmp)
            tmp.unlink(missing_ok=True)
        else:
            im = Image.open(p).convert("RGB")
            im.thumbnail((cw, ch), Image.Resampling.LANCZOS)
            bg = Image.new("RGB", (cw, ch), (16, 20, 28))
            bg.paste(im, ((cw - im.width) // 2, (ch - im.height) // 2))
            im = bg
        sheet.paste(im, (cx, cy))
        draw.rectangle([cx + 2, cy + 2, cx + 190, cy + 19], fill=(0, 0, 0))
        draw.text((cx + 6, cy + 4), fn[:28], fill=(250, 230, 80))
    sheet.save("/tmp/gta5_broll_qa_v2.jpg", quality=91)
    print("📋 Mosaico visual QA B-Rolls V2 salvo em: /tmp/gta5_broll_qa_v2.jpg")

    # 2. Docs, Portraits & Courrèges archival QA sheet (4x3)
    archival_files = [
        "aaron_garbut_rockstar_north.jpg",
        "alastair_macgregor_gdc2014.jpg",
        "thomas_morgan_digital_foundry.jpg",
        "rockstar_hd_warning_2013.png",
        "03_b1_ps3_fat_motherboard_xdr_gddr3_blur.jpg",
        "07_b2_intervention_1_dual_streaming_blur.jpg",
        "courreges_vinewood_terrain.jpg",
        "courreges_light_quads.jpg",
        "courreges_reversed_z_depth.jpg",
        "courreges_cubemap_static.png",
        "courreges_water_240x120.png",
        "courreges_franklin_mirror.jpg",
    ]
    cw2, ch2 = 420, 236
    psheet = Image.new("RGB", (4 * cw2, 3 * ch2), (10, 12, 18))
    pdraw = ImageDraw.Draw(psheet)
    for idx, fn in enumerate(archival_files):
        p = OUT_DIR / fn
        cx, cy = (idx % 4) * cw2, (idx // 4) * ch2
        im = Image.open(p).convert("RGB")
        im.thumbnail((cw2, ch2), Image.Resampling.LANCZOS)
        bg = Image.new("RGB", (cw2, ch2), (16, 20, 28))
        bg.paste(im, ((cw2 - im.width) // 2, (ch2 - im.height) // 2))
        psheet.paste(bg, (cx, cy))
        pdraw.rectangle([cx + 4, cy + 4, cx + 260, cy + 24], fill=(0, 0, 0))
        pdraw.text((cx + 8, cy + 7), fn[:34], fill=(100, 230, 255))
    psheet.save("/tmp/gta5_docs_portraits_qa.jpg", quality=92)
    print("📋 Mosaico visual QA Retratos/Arquivo salvo em: /tmp/gta5_docs_portraits_qa.jpg")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    broll_results: List[Dict[str, Any]] = []
    for spec in SINGLE_VIDEO_SPECS:
        broll_results.append(_cut_video(*spec))
    for out_name, parts in CONCAT_VIDEO_SPECS:
        broll_results.append(_concat_video(out_name, parts))
    broll_results.append(_copy_ep05_bridge())
    for img_name, src_p in IMAGE_SPECS:
        broll_results.append(_prepare_image(img_name, src_p))

    docs, portraits = _build_documentaries_and_portraits()
    diagrams = [_probe_video(OUT_DIR / f"hf_diagram_gta5_{n}.mp4") for n in ("mem_split", "dual_streaming", "vinewood_lod", "reflexos_240x120")]

    _build_qa_sheets([r["file"] for r in broll_results])

    manifest_path = PROJECT_ROOT / "faceless-toolkit" / "recordings" / "gta5_ps3" / "gta5_ps3_broll_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(
            {
                "episode": "06_gta_v_ps3",
                "brolls_count": len(broll_results),
                "documentaries_count": len(docs),
                "diagrams_count": len(diagrams),
                "portraits_and_archive_count": len(portraits),
                "brolls": sorted(broll_results, key=lambda x: x["file"]),
                "documentaries": docs,
                "diagrams": diagrams,
                "portraits_and_archive": portraits,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"✅ Manifesto B-Rolls/Docs/Diagramas salvo em: {manifest_path}")


if __name__ == "__main__":
    main()
