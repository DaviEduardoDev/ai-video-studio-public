#!/usr/bin/env python3
"""
download_gta5_extra_assets.py — Gera 44 novos B-Rolls 1080p/30fps mudo (26_.. a 69_..)
em remotion-studio/public/broll/gta5_ps3/ a partir de fontes locais em /tmp/gta5_sources_extra/
SEM tocar nos 25 B-Rolls, 3 docs, 4 diagramas ou retratos existentes.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw

TOOLKIT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOLKIT_DIR.parent
RAW_DIR = Path("/tmp/gta5_sources_extra")
OUT_DIR = PROJECT_ROOT / "remotion-studio" / "public" / "broll" / "gta5_ps3"
SCRATCH_DIR = Path(os.environ.get("SCRATCH_DIR", "/tmp/gta5_extra_scratch"))


def _vf(mode: str) -> str:
    if mode == "overscan12":
        return "scale=2180:1226:force_original_aspect_ratio=increase,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,setsar=1"
    if mode == "overscan":
        return "scale=2074:1166:force_original_aspect_ratio=increase,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,setsar=1"
    if mode == "overscan_bright":
        return "scale=2074:1166:force_original_aspect_ratio=increase,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,eq=brightness=0.08:contrast=1.15:gamma=1.22,setsar=1"
    return "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1"


def _probe_video(path: Path) -> Dict[str, Any]:
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,r_frame_rate,pix_fmt:format=duration",
                "-of", "json", str(path),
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
    src = RAW_DIR / src_name
    if not src.is_file():
        raise FileNotFoundError(f"Fonte ausente em {RAW_DIR}: {src_name}")
    dst = OUT_DIR / out_name
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{ss:.2f}", "-i", str(src), "-t", f"{dur:.2f}",
            "-an", "-vf", _vf(mode), "-r", "30",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst),
        ],
        check=True,
    )
    info = _probe_video(dst)
    print(f"🎬 {out_name:48s} | {src_name}@{ss:.0f}s | {info['duration']:.2f}s", flush=True)
    return {"source": src_name, "ss": ss, **info}


def _concat_video(out_name: str, parts: List[Tuple[str, float, float, str]]) -> Dict[str, Any]:
    dst = OUT_DIR / out_name
    with tempfile.TemporaryDirectory(prefix="gta5_extcat_") as td:
        seg_paths: List[Path] = []
        for idx, (src_name, ss, dur, mode) in enumerate(parts):
            src = RAW_DIR / src_name
            seg = Path(td) / f"seg_{idx}.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{ss:.2f}", "-i", str(src), "-t", f"{dur:.2f}",
                    "-an", "-vf", _vf(mode), "-r", "30",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18",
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
    print(f"🎬 {out_name:48s} | concat({len(parts)}) | {info['duration']:.2f}s", flush=True)
    return {"source": "concat", "parts": parts, **info}


EXTRA_SINGLE_SPECS: List[Tuple[str, str, float, float, str]] = [
    ("26_b1_gta5_downtown_cruise.mp4",               "TlyyDuXO1DQ.mp4", 112.5, 11.0, "overscan"),
    ("27_b1_gta5_360_popin_road_vanish.mp4",         "v0gPB0gdoOM.mp4",  48.0, 11.0, "pad"),
    ("28_b1_gta5_360_popin_buildings.mp4",           "v0gPB0gdoOM.mp4",  24.0, 11.0, "pad"),
    ("29_b1_gta5_highway_day_scale.mp4",             "TlyyDuXO1DQ.mp4", 130.0, 11.0, "overscan"),
    ("30_b1_gta5_city_traffic_aerial.mp4",           "_fbYyMq4cGU.mp4",  34.0, 11.0, "pad"),
    ("31_b1_gta4_ps3_640p_day_blur.mp4",             "QjGc2XBIEgQ.mp4", 266.0, 11.0, "overscan"),
    ("32_b1_gta5_ps3_720p_turnaround.mp4",           "oBgKB523_RA.mp4",   4.0, 11.0, "pad"),
    ("33_b1_gta5_vinewood_sunshine.mp4",             "uWrgU0WahC4.mp4",  46.0, 11.0, "overscan"),
    ("34_b2_gta5_los_santos_boulevard.mp4",          "TlyyDuXO1DQ.mp4", 188.0, 11.0, "overscan"),
    ("35_b2_gta5_desert_blaine_county.mp4",          "If_cH_jt2Mk.mp4",  12.0, 11.0, "overscan"),
    ("36_b2_gta5_underwater_ocean_floor.mp4",        "J3UzQ9TZwFs.mp4",  20.0, 11.0, "overscan_bright"),
    ("37_b2_gta5_fast_freeway_stream.mp4",           "_fbYyMq4cGU.mp4", 170.0, 11.0, "pad"),
    ("38_b2_gta5_ps3_city_install_scale.mp4",        "TlyyDuXO1DQ.mp4", 150.0, 11.0, "overscan"),
    ("39_b2_gta5_x360_city_dvd_stream.mp4",          "oBgKB523_RA.mp4", 102.0, 11.0, "pad"),
    ("40_b2_gta5_highway_highspeed_blur.mp4",        "_fbYyMq4cGU.mp4",  60.0, 11.0, "pad"),
    ("41_b2_gta5_psn_digital_popin_2.mp4",           "TlyyDuXO1DQ.mp4",  28.0, 11.0, "pad"),
    ("42_b2_gta5_psn_digital_popin_3.mp4",           "TlyyDuXO1DQ.mp4",  70.0, 11.0, "pad"),
    ("43_b2_gta5_art_direction_sunset.mp4",          "uWrgU0WahC4.mp4",  94.0, 11.0, "overscan"),
    ("44_b2_gta5_sandy_shores_street.mp4",           "If_cH_jt2Mk.mp4", 196.0, 11.0, "overscan"),
    ("45_b2_gta5_radio_night_cruise.mp4",            "D0sXbfAwOVU.mp4",   8.0, 11.0, "overscan"),
    ("46_b3_gta5_vinewood_night_overlook.mp4",       "D0sXbfAwOVU.mp4",  72.0, 11.0, "overscan"),
    ("47_b3_gta5_distant_mountains_horizon.mp4",     "uWrgU0WahC4.mp4",  72.0, 11.0, "overscan"),
    ("48_b3_gta5_night_street_headlights.mp4",       "rzhw8jhghvQ.mp4",  32.0, 11.0, "overscan"),
    ("49_b3_gta5_lazer_fighter_jet_ps3.mp4",         "OqrQrDgbuc8.mp4",   6.0, 11.0, "overscan12"),
    ("50_b3_gta5_high_altitude_lod_flight.mp4",      "OqrQrDgbuc8.mp4",  76.0, 11.0, "overscan12"),
    ("51_b3_gta5_character_switch_2.mp4",            "Yb7i5G0Hywk.mp4",  18.0, 14.0, "overscan"),
    ("52_b4_gta5_golden_hour_cinema.mp4",            "rzhw8jhghvQ.mp4",  54.0, 11.0, "overscan"),
    ("53_b4_uncharted2_ps3_tonemap.mp4",             "pvnbD0xPYOg.mp4", 104.0, 11.0, "overscan"),
    ("54_b4_gta5_sky_clouds_horizon.mp4",            "_fbYyMq4cGU.mp4", 202.0, 11.0, "pad"),
    ("55_b4_gta5_car_paint_reflection_close.mp4",    "D0sXbfAwOVU.mp4", 108.0, 11.0, "overscan"),
    ("56_b4_gta5_pool_ocean_waves.mp4",              "oBgKB523_RA.mp4", 382.0, 11.0, "pad"),
    ("57_b5_gta5_sports_car_traffic_clones.mp4",     "_fbYyMq4cGU.mp4", 174.0, 11.0, "pad"),
    ("58_b5_gta5_pedestrians_vespucci.mp4",          "oBgKB523_RA.mp4", 194.0, 11.0, "pad"),
    ("60_b5_gta5_ps3_police_chase_fps.mp4",          "_fbYyMq4cGU.mp4", 128.0, 11.0, "pad"),
    ("61_b5_gta5_df_720p_fxaa_comparison.mp4",       "oBgKB523_RA.mp4",  30.0, 11.0, "pad"),
    ("62_b5_gta5_df_shadow_cascades_split.mp4",      "oBgKB523_RA.mp4", 144.0, 11.0, "pad"),
    ("63_b5_gta5_df_cutscene_2fps_360.mp4",          "oBgKB523_RA.mp4", 250.0, 11.0, "pad"),
    ("64_b5_gta5_df_verdict_ps3_win.mp4",            "oBgKB523_RA.mp4", 292.0, 11.0, "pad"),
    ("65_b6_gta5_ps4_1080p_city_upgrade.mp4",        "pBkCB1zRIx4.mp4", 254.0, 11.0, "pad"),
    ("66_b6_gta5_ps4_chop_fur_closeup.mp4",          "pBkCB1zRIx4.mp4",  22.0, 11.0, "pad"),
    ("67_b6_gta5_ps4_firstperson_parallax.mp4",      "pBkCB1zRIx4.mp4", 286.0, 11.0, "pad"),
    ("68_b2_gta5_360_pier_fast_popin.mp4",           "v0gPB0gdoOM.mp4",  88.0, 11.0, "pad"),
    ("69_b5_gta5_desert_shootout_fps.mp4",           "_fbYyMq4cGU.mp4",  92.0, 11.0, "pad"),
]

EXTRA_CONCAT_SPECS: List[Tuple[str, List[Tuple[str, float, float, str]]]] = [
    (
        "59_b5_gta4_vs_gta5_euphoria_ragdoll.mp4",
        [
            ("QjGc2XBIEgQ.mp4", 246.0, 6.0, "overscan"),
            ("QjGc2XBIEgQ.mp4", 224.0, 6.0, "overscan"),
        ],
    ),
]


def _build_qa_sheets(files: List[str]) -> None:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    for page, chunk in enumerate((files[:22], files[22:]), 1):
        cols, w, h = 4, 340, 192
        rows = (len(chunk) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * w, rows * h), (14, 18, 26))
        draw = ImageDraw.Draw(canvas)
        for i, fn in enumerate(chunk):
            p = OUT_DIR / fn
            tmp = SCRATCH_DIR / f"_qax_{page}_{i}.jpg"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "4.5", "-i", str(p), "-frames:v", "1", "-vf", f"scale={w}:{h}", str(tmp)], check=True)
            x, y = (i % cols) * w, (i // cols) * h
            canvas.paste(Image.open(tmp), (x, y))
            tmp.unlink(missing_ok=True)
            draw.rectangle([x, y, x + w, y + 20], fill=(0, 0, 0))
            draw.text((x + 4, y + 3), fn[:40], fill=(120, 255, 180))
        out_jpg = SCRATCH_DIR / f"qa_new_brolls_{page}.jpg"
        canvas.save(out_jpg, quality=88)
        print(f"📋 Salvo mosaico QA: {out_jpg}")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []
    for spec in EXTRA_SINGLE_SPECS:
        results.append(_cut_video(*spec))
    for out_name, parts in EXTRA_CONCAT_SPECS:
        results.append(_concat_video(out_name, parts))

    results_sorted = sorted(results, key=lambda x: x["file"])
    _build_qa_sheets([r["file"] for r in results_sorted])

    arch_files = sorted(p.name for p in OUT_DIR.glob("arch_*"))
    manifest_p = TOOLKIT_DIR / "recordings" / "gta5_ps3" / "gta5_ps3_extra_assets_manifest.json"
    manifest_p.write_text(
        json.dumps(
            {
                "extra_brolls_count": len(results_sorted),
                "arch_images_count": len(arch_files),
                "extra_brolls": results_sorted,
                "arch_images": arch_files,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"✅ Gerados {len(results_sorted)} novos B-Rolls + {len(arch_files)} imagens arch_*")


if __name__ == "__main__":
    main()
