#!/usr/bin/env python3
"""
build_bearpixel_shorts.py — Pipeline Universal Pós-Render de 5 Cortes Verticais (9:16)
  - 3 YouTube Shorts (35s–55s, reutilizados no TikTok -> BearPixelShort01..03)
  - 2 Cortes Extras TikTok (62s–75s -> BearPixelTikTok01..02)
  - Total: 5 cortes verticais por episódio para o TikTok via Buffer API
Canal: Bear Pixel / AI Video Studio

Fluxo executado após a renderização do vídeo final 16:9:
  1. Localiza narração limpa (`voiceover.mp3`/`.wav` ou faixa de áudio do MP4 final),
     transcrição palavra-por-palavra (`captions.json` ou via `transcribe.py`) e catálogo B-Roll.
  2. Cura 5 janelas autossuficientes em frases completas (3 YouTube Shorts + 2 extras TikTok,
     sem sobreposição sempre que a narração comportar) via OpenRouter ou modo heurístico `--no-ai`.
  3. Recorta áudios MP3 em ritmo dinâmico (`atempo=1.08` com `highpass` + `loudnorm` + tail fade)
     garantindo `+20 frames` (~0.66s) de respiro após a última palavra falada.
  4. Constrói timelines contínuas estritas de 3.0s a 4.5s (90–135 frames) por corte com
     0 repetições de arquivo por vídeo vertical (segmentando clipes longos com `cropdetect` quando
     preciso) e grava `remotion-studio/src/shorts-data.json` + cópia + `tiktok-buffer-manifest.json`
     em `out/shorts/<slug>/`.
  5. Opcionalmente renderiza os cortes (`BearPixelShort01..03` + `BearPixelTikTok01..02`) e executa
     `rea_bridge.py audit --profile 9:16`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
REMOTION_DIR = REPO_ROOT / "remotion-studio"

FPS = 30
MIN_SCENE_FRAMES = 90   # 3.0s @ 30fps
MAX_SCENE_FRAMES = 135  # 4.5s @ 30fps
END_BREATH_FRAMES = 20  # ~0.66s após a última palavra falada
MIN_SHORT_SEC = 35.0
MAX_AUDIO_SEC = 52.8

DEFAULT_YT_SHORTS = 3
DEFAULT_TIKTOK_EXTRAS = 2
MIN_TIKTOK_EXTRA_SEC = 62.0
MAX_TIKTOK_EXTRA_AUDIO_SEC = 78.0
DEFAULT_YT_CTA = "VÍDEO COMPLETO NO LINK ABAIXO"
DEFAULT_TIKTOK_CTA = "VÍDEO COMPLETO NO YOUTUBE • BEAR PIXEL"

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-_")
    return clean or "bearpixel-video"


def ffprobe_media(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    return json.loads(out)


def ffprobe_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def detect_video_crop(video_path: Path, sample_sec: float = 1.0) -> str | None:
    """Detecta e remove barras pretas (letterbox/pillarbox) preservando dimensões pares."""
    try:
        info = ffprobe_media(video_path)
        streams = info.get("streams") or []
        if not streams:
            return None
        orig_w = int(streams[0]["width"])
        orig_h = int(streams[0]["height"])
        proc = subprocess.run(
            [
                "ffmpeg",
                "-ss",
                f"{max(0.0, sample_sec):.2f}",
                "-t",
                "3.0",
                "-i",
                str(video_path),
                "-vf",
                "cropdetect=24:16:0",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        matches = re.findall(r"crop=(\d+:\d+:\d+:\d+)", proc.stderr)
        if not matches:
            return None
        w, h, x, y = (int(v) for v in matches[-1].split(":"))
        if w < orig_w * 0.45 or h < orig_h * 0.45:
            return None
        if w == orig_w and h == orig_h:
            return None
        # Garante dimensões pares e recuo mínimo para eliminar bordas residuais
        w = max(64, (w - (w % 2)))
        h = max(64, (h - (h % 2)))
        return f"crop={w}:{h}:{x}:{y}"
    except Exception:
        return None


def clean_whisper_words(raw_words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normaliza termos técnicos e capitalização pós-pontuação mantendo timestamps exatos."""
    single_map = {
        "playstation": "PlayStation",
        "nintendo": "Nintendo",
        "gameboy": "Game Boy",
        "game": "Game",
        "midi": "MIDI",
        "2d": "2D",
        "3d": "3D",
        "n64": "N64",
        "ps1": "PS1",
        "gba": "GBA",
        "snes": "SNES",
        "cpu": "CPU",
        "gpu": "GPU",
        "fps": "FPS",
        "mb": "MB",
        "kb": "KB",
        "gb": "GB",
    }

    words: list[dict[str, Any]] = []
    prev_ended_sentence = True
    for item in raw_words:
        tok = str(item.get("word", "")).strip()
        if not tok:
            continue
        m = re.match(r"^([A-Za-zÀ-ÿ0-9-]+)(.*)$", tok)
        if m:
            stem, trail = m.groups()
            repl = single_map.get(stem.lower())
            if repl:
                tok = repl + trail
            elif prev_ended_sentence and stem[0].islower():
                tok = stem[0].upper() + stem[1:] + trail
        prev_ended_sentence = bool(re.search(r"[.!?]$", tok))
        words.append(
            {
                "word": tok,
                "start": round(float(item["start"]), 3),
                "end": round(float(item["end"]), 3),
            }
        )
    return words


def build_sentence_chapters_from_words(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Agrupa palavras em frases completas usando pontuação e pausas >= 0.48s."""
    chapters: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []

    def flush() -> None:
        if not cur:
            return
        s_t = round(float(cur[0]["start"]), 3)
        e_t = round(float(cur[-1]["end"]), 3)
        chapters.append(
            {
                "id": len(chapters) + 1,
                "start_sec": s_t,
                "end_sec": e_t,
                "duration_sec": round(e_t - s_t, 2),
                "text": " ".join(w["word"] for w in cur),
            }
        )
        cur.clear()

    for idx, w in enumerate(words):
        if cur and (w["start"] - cur[-1]["end"] >= 0.48):
            flush()
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]) and len(cur) >= 3:
            flush()
        elif idx == len(words) - 1:
            flush()
    return chapters


def resolve_voice_and_captions(
    remotion_dir: Path,
    toolkit_dir: Path,
    public_shorts_dir: Path,
    video_path: Path | None,
    audio_arg: Path | None,
    captions_arg: Path | None,
    fps: int = FPS,
) -> tuple[Path, list[dict[str, Any]]]:
    """Localiza áudio limpo de voz + transcrição palavra-por-palavra (rodando Whisper se preciso)."""
    audio_path: Path | None = audio_arg if (audio_arg and audio_arg.exists()) else None
    video_dur = ffprobe_audio_duration(video_path) if (video_path and video_path.exists()) else None

    if audio_path is None:
        candidates = [
            remotion_dir / "public/voiceover.wav",
            remotion_dir / "public/voiceover.mp3",
            toolkit_dir / "assets/voiceover.mp3",
        ]
        for cand in candidates:
            if not cand.exists():
                continue
            cand_dur = ffprobe_audio_duration(cand)
            if video_dur is not None and abs(cand_dur - video_dur) > max(20.0, video_dur * 0.25):
                continue
            audio_path = cand
            break

    if audio_path is None and video_path and video_path.exists():
        extracted = public_shorts_dir / "source_voice.wav"
        extracted.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(video_path), "-vn", "-acodec", "pcm_s16le", "-ar", "44100", str(extracted)],
            check=True,
        )
        audio_path = extracted

    if audio_path is None:
        raise FileNotFoundError("Nenhum áudio de narração encontrado (passe --audio ou --video).")

    audio_dur = ffprobe_audio_duration(audio_path)

    raw_words: list[dict[str, Any]] | None = None
    caption_candidates: list[Path] = []
    if captions_arg and captions_arg.exists():
        caption_candidates.append(captions_arg)
    caption_candidates.extend(
        [
            audio_path.with_suffix(".captions.json"),
            remotion_dir / "src/captions.json",
        ]
    )
    for cap_path in caption_candidates:
        if not cap_path.exists():
            continue
        try:
            loaded = json.loads(cap_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list) and loaded and "word" in loaded[0]:
                last_end = float(loaded[-1]["end"])
                if abs(last_end - audio_dur) <= max(20.0, audio_dur * 0.28):
                    raw_words = loaded
                    break
        except Exception:
            continue

    if not raw_words:
        transcribe_script = toolkit_dir / "transcribe.py"
        print(f"📝 Transcrevendo '{audio_path.name}' com Faster-Whisper para gerar timestamps palavra-por-palavra...")
        subprocess.run([sys.executable, str(transcribe_script), str(audio_path), "small"], check=True)
        sidecar = audio_path.with_suffix(".captions.json")
        target = sidecar if sidecar.exists() else (remotion_dir / "src/captions.json")
        raw_words = json.loads(target.read_text(encoding="utf-8"))

    return audio_path, clean_whisper_words(raw_words)


def _timeline_metadata_by_src(timeline_path: Path | None, public_dir: Path) -> dict[str, dict[str, Any]]:
    meta_by_src: dict[str, dict[str, Any]] = {}
    if not timeline_path or not timeline_path.exists():
        return meta_by_src
    try:
        items = json.loads(timeline_path.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            return meta_by_src
        for item in items:
            src = str(item.get("src", "")).lstrip("/")
            if not src.startswith("broll/") or not (public_dir / src).exists():
                continue
            label_parts = [
                str(item.get(k) or "").strip()
                for k in ("caption_label", "tech_card", "game_title", "chapter_title", "search_query")
            ]
            desc = " | ".join(p for p in label_parts if p) or Path(src).stem.replace("_", " ")
            info = meta_by_src.setdefault(src, {"desc": desc, "ranges_sec": []})
            sf = item.get("startFrame", item.get("start_frame"))
            ef = item.get("end_frame")
            if sf is not None:
                dur = item.get("durationInFrames") or (max(30, int(ef) - int(sf)) if ef is not None else 150)
                info["ranges_sec"].append((round(int(sf) / FPS, 2), round((int(sf) + int(dur)) / FPS, 2)))
    except Exception:
        pass
    return meta_by_src


def discover_broll_catalog(
    remotion_dir: Path,
    broll_dir: Path | None = None,
    timeline_path: Path | None = None,
    video_path: Path | None = None,
    clips_out_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """
    Cataloga imagens e vídeos disponíveis sem contaminar com subpastas de episódios antigos.
    """
    public_dir = remotion_dir / "public"
    tl_meta = _timeline_metadata_by_src(timeline_path, public_dir)

    candidates: list[Path] = []
    seen_rel: set[str] = set()

    for rel_src in tl_meta:
        p = public_dir / rel_src
        if p.exists() and rel_src not in seen_rel:
            seen_rel.add(rel_src)
            candidates.append(p)

    scan_dir = broll_dir or (public_dir / "broll")
    if scan_dir.exists():
        for p in sorted(scan_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in (VIDEO_EXTS | IMAGE_EXTS):
                rel = str(p.relative_to(public_dir)).replace("\\", "/")
                if rel not in seen_rel:
                    seen_rel.add(rel)
                    candidates.append(p)

        if not candidates:
            for p in sorted(scan_dir.rglob("*")):
                if p.is_file() and p.suffix.lower() in (VIDEO_EXTS | IMAGE_EXTS):
                    rel = str(p.relative_to(public_dir)).replace("\\", "/")
                    if rel not in seen_rel:
                        seen_rel.add(rel)
                        candidates.append(p)

    # Fallback final se o vídeo foi renderizado sem arquivos soltos em public/broll/
    has_video = any(p.suffix.lower() in VIDEO_EXTS for p in candidates)
    if not has_video and video_path and video_path.exists() and clips_out_dir:
        clips_out_dir.mkdir(parents=True, exist_ok=True)
        vid_dur = ffprobe_audio_duration(video_path)
        n_samples = max(6, min(14, int(vid_dur // 12)))
        crop_filter = detect_video_crop(video_path, sample_sec=min(5.0, vid_dur * 0.2))
        vf = f"{crop_filter},scale=1280:-2:flags=lanczos,fps=30,format=yuv420p" if crop_filter else "scale=1280:-2:flags=lanczos,fps=30,format=yuv420p"
        for idx in range(n_samples):
            st = round(min(max(0.0, vid_dur - 6.0), (vid_dur / (n_samples + 1)) * (idx + 1)), 2)
            out_clip = clips_out_dir / f"main_extract_{idx+1:02d}.mp4"
            if not out_clip.exists():
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", f"{st:.2f}", "-t", "5.0", "-i", str(video_path), "-an", "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "19", str(out_clip)],
                    check=True,
                )
            rel = str(out_clip.relative_to(public_dir)).replace("\\", "/")
            if rel not in seen_rel:
                seen_rel.add(rel)
                candidates.append(out_clip)

    catalog: list[dict[str, Any]] = []
    for p in candidates:
        rel = str(p.relative_to(public_dir)).replace("\\", "/")
        is_video = p.suffix.lower() in VIDEO_EXTS
        clip_frames = 150
        dur_sec = 5.0
        if is_video:
            try:
                info = ffprobe_media(p)
                dur_sec = float((info.get("format") or {}).get("duration") or 5.0)
                clip_frames = max(30, int(math.floor(dur_sec * FPS)))
            except Exception:
                dur_sec = 5.0
                clip_frames = 150
        t_info = tl_meta.get(rel, {})
        catalog.append(
            {
                "id": p.stem,
                "path": str(p),
                "src": rel,
                "media_type": "video" if is_video else "image",
                "duration_sec": round(dur_sec, 2),
                "clip_frames": clip_frames,
                "description": t_info.get("desc") or p.stem.replace("_", " "),
                "ranges_sec": t_info.get("ranges_sec") or [],
            }
        )
    return catalog


def split_or_extend_unique_video_clips(
    catalog: list[dict[str, Any]],
    public_dir: Path,
    clips_out_dir: Path,
    sanitize_crop: bool = False,
) -> list[dict[str, Any]]:
    """
    Para vídeos B-Roll longos (>= 8.5s), pré-segmenta trechos não sobrepostos (4.8s cada)
    para garantir cortes dinâmicos de 3.0s–4.5s sem repetir o mesmo arquivo no mesmo Short.
    """
    clips_out_dir.mkdir(parents=True, exist_ok=True)
    expanded = list(catalog)
    seen_ids = {a["id"] for a in expanded}

    for asset in catalog:
        if asset["media_type"] != "video":
            continue
        src_path = Path(asset["path"])
        dur = float(asset["duration_sec"])
        if dur < 8.5 or not src_path.exists():
            continue

        crop_filter = detect_video_crop(src_path, sample_sec=1.5) if sanitize_crop else None
        seg_len = 4.6
        max_segs = min(4, int(dur // seg_len))
        for seg_idx in range(1, max_segs):
            ss = round(seg_idx * seg_len, 2)
            if ss + 3.2 > dur:
                break
            seg_id = f"{asset['id']}__seg{seg_idx+1}"
            if seg_id in seen_ids:
                continue
            out_seg = clips_out_dir / f"{seg_id}.mp4"
            if not out_seg.exists():
                vf_parts = [p for p in [crop_filter, "fps=30", "format=yuv420p"] if p]
                subprocess.run(
                    [
                        "ffmpeg",
                        "-y",
                        "-v",
                        "error",
                        "-ss",
                        f"{ss:.2f}",
                        "-t",
                        f"{min(seg_len, dur - ss):.2f}",
                        "-i",
                        str(src_path),
                        "-an",
                        "-vf",
                        ",".join(vf_parts),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "fast",
                        "-crf",
                        "18",
                        str(out_seg),
                    ],
                    check=True,
                )
            seg_dur = ffprobe_audio_duration(out_seg)
            seen_ids.add(seg_id)
            expanded.append(
                {
                    "id": seg_id,
                    "path": str(out_seg),
                    "src": str(out_seg.relative_to(public_dir)).replace("\\", "/"),
                    "media_type": "video",
                    "duration_sec": round(seg_dur, 2),
                    "clip_frames": max(30, int(math.floor(seg_dur * FPS))),
                    "description": f"{asset['description']} (parte {seg_idx+1})",
                    "ranges_sec": asset.get("ranges_sec") or [],
                }
            )
    return expanded


def _sanitize_hook_title(raw_title: str, fallback: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(raw_title or "").replace("//", " ").strip().upper())
    return cleaned or fallback


def _make_heuristic_hook(chapters_slice: list[dict[str, Any]], idx: int, topic_hint: str) -> str:
    combined = " ".join(c["text"] for c in chapters_slice)
    num_match = re.search(r"\b(\d+\s*(?:MB|GB|KB|FPS|BIT|BITS|CDS?|ANOS|MIL))\b", combined, re.IGNORECASE)
    if num_match:
        token = num_match.group(1).upper()
        base = re.sub(r"[^A-ZÀ-Ÿ0-9 ]", "", (topic_hint or "SEGREDO TÉCNICO").upper()).split()[:3]
        prefix = " ".join(base) if base else "SEGREDO TÉCNICO"
        return f"{prefix}: O PODER DE {token}!"
    words = [w.strip(".,!?:;\"'") for w in chapters_slice[0]["text"].split() if len(w.strip(".,!?:;\"'")) >= 3]
    snippet = " ".join(words[:5]).upper()
    return snippet or f"SEGREDO #{idx}: ENGENHARIA RETRÔ"


def _build_slot_definitions(
    yt_count: int,
    tiktok_extra_count: int,
) -> list[dict[str, Any]]:
    slots: list[dict[str, Any]] = []
    for i in range(1, max(0, yt_count) + 1):
        slots.append(
            {
                "id": f"short_{i:02d}",
                "slot_type": "youtube_short",
                "target_platforms": ["youtube", "tiktok"],
                "min_sec": MIN_SHORT_SEC,
                "target_max_sec": 47.0,
            }
        )
    for j in range(1, max(0, tiktok_extra_count) + 1):
        slots.append(
            {
                "id": f"tiktok_{j:02d}",
                "slot_type": "tiktok_extra",
                "target_platforms": ["tiktok"],
                "min_sec": MIN_TIKTOK_EXTRA_SEC,
                "target_max_sec": 75.0,
            }
        )
    return slots


def curate_shorts_heuristic(
    chapters: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    topic_hint: str = "",
    yt_count: int = DEFAULT_YT_SHORTS,
    tiktok_extra_count: int = DEFAULT_TIKTOK_EXTRAS,
) -> list[dict[str, Any]]:
    """
    Seleção determinística de janelas em frases completas (sem API):
      - Primeiro os Shorts do YouTube (`youtube_short`, 35s–55s)
      - Depois os cortes extras exclusivos do TikTok (`tiktok_extra`, 60s–82s quando couber)
    Prioriza trechos sem sobreposição sempre que a narração comportar os blocos.
    """
    if not chapters:
        raise ValueError("Nenhum capítulo encontrado para gerar Shorts.")

    slots = _build_slot_definitions(yt_count, tiktok_extra_count)
    total_windows = len(slots)
    if total_windows == 0:
        return []

    total_dur = chapters[-1]["end_sec"] - chapters[0]["start_sec"]
    overlap_floor = max(108.0 if total_windows <= 3 else 0.0, total_windows * 28.0)
    allow_overlap = total_dur < overlap_floor

    if len(chapters) <= total_windows:
        return [
            {
                "id": slot["id"],
                "slot_type": slot["slot_type"],
                "target_platforms": slot["target_platforms"],
                "start_chapter_id": chapters[0]["id"],
                "end_chapter_id": chapters[-1]["id"],
                "atempo": 1.0,
                "hook_title": _make_heuristic_hook(chapters, idx, topic_hint),
                "scenes": [{"asset_id": a["id"], "weight": 1.0} for a in catalog[:14]],
            }
            for idx, slot in enumerate(slots, start=1)
        ]

    # Adapta metas de duração caso a narração seja média (< soma das durações ideais)
    full_min_budget = sum(float(s["min_sec"]) for s in slots)
    compact_mode = (not allow_overlap) and (total_dur < full_min_budget + 8.0)
    for s in slots:
        if compact_mode:
            avg_slot = total_dur / total_windows
            eff_min = max(18.0, min(float(s["min_sec"]), avg_slot * 0.85))
            eff_max = max(eff_min + 2.0, min(float(s["target_max_sec"]), avg_slot * 0.96))
        else:
            eff_min = float(s["min_sec"])
            eff_max = float(s["target_max_sec"])
        s["eff_min"] = eff_min
        s["eff_max"] = eff_max
        s["weight"] = (eff_min + eff_max) * 0.5

    total_weight = sum(float(s["weight"]) for s in slots) or 1.0
    anchors_ratio: list[float] = []
    cum_w = 0.0
    for s in slots:
        anchors_ratio.append(cum_w / total_weight)
        cum_w += float(s["weight"])

    curated: list[dict[str, Any]] = []
    used_until_idx = -1

    for s_idx, slot in enumerate(slots):
        eff_min = float(slot["eff_min"])
        eff_max = float(slot["eff_max"])
        rem_min_sec = sum(float(rem_s["eff_min"]) for rem_s in slots[s_idx + 1 :])

        anchor_idx = int(round((len(chapters) - 1) * anchors_ratio[s_idx]))
        start_idx = anchor_idx if allow_overlap else max(used_until_idx + 1, anchor_idx)
        if not allow_overlap:
            # Garante capítulos suficientes para o slot atual + slots seguintes
            max_start = len(chapters) - (total_windows - s_idx)
            start_idx = min(start_idx, max(used_until_idx + 1, max_start))
        if start_idx >= len(chapters):
            start_idx = max(0, len(chapters) - 1)

        # Ajusta início para trás se faltarem < eff_min + reserva dos próximos slots até o fim
        needed_tail = eff_min + (0.0 if allow_overlap else rem_min_sec)
        while start_idx > 0 and (chapters[-1]["end_sec"] - chapters[start_idx]["start_sec"]) < needed_tail:
            if not allow_overlap and start_idx - 1 <= used_until_idx:
                break
            start_idx -= 1

        max_allowed_end_idx = len(chapters) - 1 if allow_overlap else len(chapters) - 1 - (total_windows - s_idx - 1)
        end_idx = start_idx
        while end_idx + 1 <= max_allowed_end_idx:
            cand_raw = chapters[end_idx + 1]["end_sec"] - chapters[start_idx]["start_sec"]
            if cand_raw / 1.08 > eff_max:
                break
            if not allow_overlap and rem_min_sec > 0 and end_idx + 2 < len(chapters):
                tail_after = chapters[-1]["end_sec"] - chapters[end_idx + 2]["start_sec"]
                if tail_after < rem_min_sec:
                    break
            end_idx += 1

        while (
            (chapters[end_idx]["end_sec"] - chapters[start_idx]["start_sec"]) < eff_min
            and end_idx + 1 <= max_allowed_end_idx
        ):
            if not allow_overlap and rem_min_sec > 0 and end_idx + 2 < len(chapters):
                tail_after = chapters[-1]["end_sec"] - chapters[end_idx + 2]["start_sec"]
                if tail_after < rem_min_sec:
                    break
            end_idx += 1

        raw_dur = chapters[end_idx]["end_sec"] - chapters[start_idx]["start_sec"]
        atempo = 1.08 if raw_dur / 1.08 >= eff_min else 1.0
        used_until_idx = end_idx

        s_sec = chapters[start_idx]["start_sec"]
        e_sec = chapters[end_idx]["end_sec"]
        matched = _rank_assets_for_window(catalog, s_sec, e_sec)
        curated.append(
            {
                "id": slot["id"],
                "slot_type": slot["slot_type"],
                "target_platforms": slot["target_platforms"],
                "start_chapter_id": chapters[start_idx]["id"],
                "end_chapter_id": chapters[end_idx]["id"],
                "atempo": atempo,
                "hook_title": _make_heuristic_hook(chapters[start_idx : end_idx + 1], s_idx + 1, topic_hint),
                "scenes": [{"asset_id": a["id"], "weight": 1.0} for a in matched[:24]],
            }
        )
    return curated


def _rank_assets_for_window(catalog: list[dict[str, Any]], start_sec: float, end_sec: float) -> list[dict[str, Any]]:
    """Ordena assets priorizando aqueles cujas marcações na timeline caem dentro [start_sec, end_sec]."""
    in_window: list[tuple[float, dict[str, Any]]] = []
    fallback_videos: list[dict[str, Any]] = []
    fallback_images: list[dict[str, Any]] = []

    for a in catalog:
        ranges = a.get("ranges_sec") or []
        overlaps = [rs for rs, re_s in ranges if re_s >= start_sec - 2.0 and rs <= end_sec + 2.0]
        if overlaps:
            in_window.append((min(overlaps), a))
        elif a["media_type"] == "video":
            fallback_videos.append(a)
        else:
            fallback_images.append(a)

    in_window.sort(key=lambda x: x[0])
    ordered = [a for _, a in in_window]
    for a in fallback_videos + fallback_images:
        if a not in ordered:
            ordered.append(a)
    return ordered


def curate_shorts_openrouter(
    chapters: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    topic_hint: str = "",
    yt_count: int = DEFAULT_YT_SHORTS,
    tiktok_extra_count: int = DEFAULT_TIKTOK_EXTRAS,
) -> list[dict[str, Any]]:
    """Chama anthropic/claude-sonnet-4.5 via OpenRouter para selecionar N ganchos (YT Shorts + Extras TikTok)."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    model = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()
    if not api_key or api_key == "COLE_SUA_CHAVE_AQUI":
        raise RuntimeError("OPENROUTER_API_KEY ausente")

    total_windows = yt_count + tiktok_extra_count
    if total_windows <= 0:
        return []

    chapters_text = "\n".join(
        f"ID {c['id']:02d} | {c['start_sec']:6.2f}s -> {c['end_sec']:6.2f}s ({c['duration_sec']:4.2f}s) | {c['text']}"
        for c in chapters
    )
    catalog_text = "\n".join(
        f"- id: \"{a['id']}\" | type: \"{a['media_type']}\" | dur: {a['duration_sec']}s | {a['description']}"
        for a in catalog[:80]
    )

    tiktok_instruction = (
        f"- Os últimos **{tiktok_extra_count}** itens devem ter `id` `'tiktok_01'..` e `slot_type: \"tiktok_extra\"` "
        f"(cortes extras exclusivos para TikTok visando **60.0s a 82.0s** após `atempo`, ou `35.0s–58.0s` caso a narração total seja curta demais)."
        if tiktok_extra_count > 0
        else ""
    )

    prompt = f"""Você é o Editor-Chefe Sênior de Shorts/TikTok e Diretor de Retenção do canal Bear Pixel.
Tema do vídeo principal: {topic_hint or 'Engenharia e História dos Videogames'}

Selecione **{total_windows} trechos autossuficientes** desta narração sem sobreposição entre si:
- Os primeiros **{yt_count}** itens devem ter `id` `'short_01'..` e `slot_type: "youtube_short"` (YouTube Shorts de **35.0s a 51.5s** após `atempo`, que também serão postados no TikTok).
{tiktok_instruction}

REGRAS ESTRITAS:
1. Cada corte deve começar e terminar EXATAMENTE em limites de frases completas (`start_chapter_id` .. `end_chapter_id`), sem sobrepor outros cortes sempre que a narração total permitir.
2. `atempo`: use `1.08` quando `raw_duration / 1.08` respeitar a faixa mínima do slot (`>= 35s` YT ou `>= 60s` TikTok extra), senão `1.0`.
3. `hook_title`: CAIXA ALTA com acentuação correta em Português, curto e magnético (3 a 6 palavras), SEM `"//"`.
4. `scenes`: monte entre **10 e 20 cenas** usando os IDs do catálogo abaixo:
   - PROIBIDO repetir `asset_id` dentro do mesmo vídeo vertical.
   - `scenes[0]` DEVE ser `type: "video"` para abrir com movimento imediato.
   - Alterne clipes de gameplay (`video`) com hardware/capas/diagramas (`image`) sincronizados ao assunto falado no trecho; use `weight` entre `3.0` e `4.5` (em segundos aproximados de cada corte!).

CAPÍTULOS:
{chapters_text}

CATÁLOGO DISPONÍVEL:
{catalog_text}

Retorne ESTRITAMENTE um JSON Array válido com {total_windows} objetos:
[
  {{
    "id": "short_01",
    "slot_type": "youtube_short",
    "start_chapter_id": 1,
    "end_chapter_id": 8,
    "atempo": 1.08,
    "hook_title": "O MILAGRE EM POUCOS MEGABYTES!",
    "scenes": [
      {{ "asset_id": "exemplo_video", "weight": 3.8 }},
      {{ "asset_id": "exemplo_img", "weight": 3.5 }}
    ]
  }}
]
"""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.15,
        "max_tokens": 6000,
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/ai-video-studio",
            "X-Title": "Bear Pixel - Pipeline Vertical 5 Cortes",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    raw_content = res["choices"][0]["message"]["content"].strip()
    if "```json" in raw_content:
        raw_content = raw_content.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in raw_content:
        raw_content = raw_content.split("```", 1)[1].split("```", 1)[0].strip()
    curated = json.loads(raw_content)
    if not isinstance(curated, list) or len(curated) != total_windows:
        raise ValueError(f"Esperados {total_windows} cortes na resposta da API: {raw_content[:200]}")

    for idx, item in enumerate(curated):
        is_extra = idx >= yt_count or str(item.get("id", "")).startswith("tiktok_") or item.get("slot_type") == "tiktok_extra"
        if is_extra:
            item["slot_type"] = "tiktok_extra"
            item["target_platforms"] = ["tiktok"]
        else:
            item["slot_type"] = "youtube_short"
            item["target_platforms"] = ["youtube", "tiktok"]
    return curated


def build_timed_scenes(
    total_frames: int,
    preferred_assets: list[tuple[dict[str, Any], float]],
    catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Constrói sequência contínua de cenas garantindo rigorosamente:
      - Zero repetições de `src` no mesmo Short.
      - Cada corte com duração entre 90 e 135 frames (3.0s–4.5s) sempre que houver >= 90f restantes.
      - Primeira cena do Short é `video` e toda imagem herda o último `background_video`.
    """
    # Escolhe quantidade de cortes N tal que total_frames / N fique no centro de [90, 135] (~115f = 3.83s)
    ideal_count = max(1, int(round(total_frames / 115.0)))
    while ideal_count * MAX_SCENE_FRAMES < total_frames:
        ideal_count += 1
    while ideal_count > 1 and total_frames // ideal_count < MIN_SCENE_FRAMES:
        ideal_count -= 1

    # Seleciona exatamente ideal_count assets únicos (respeitando preferência da IA e garantindo vídeo inicial)
    selected: list[dict[str, Any]] = []
    used_src: set[str] = set()
    for asset, _ in preferred_assets:
        if asset["src"] not in used_src:
            used_src.add(asset["src"])
            selected.append(asset)
        if len(selected) >= ideal_count:
            break

    if len(selected) < ideal_count:
        for asset in catalog:
            if asset["src"] not in used_src:
                used_src.add(asset["src"])
                selected.append(asset)
            if len(selected) >= ideal_count:
                break

    if not selected:
        raise RuntimeError("Catálogo vazio: não há B-Rolls disponíveis para montar cenas.")

    # Garante que scenes[0] seja vídeo para movimento imediato no frame 0
    if selected[0]["media_type"] != "video":
        vid_idx = next((i for i, a in enumerate(selected) if a["media_type"] == "video"), None)
        if vid_idx is not None:
            selected[0], selected[vid_idx] = selected[vid_idx], selected[0]
        else:
            fallback_vid = next((a for a in catalog if a["media_type"] == "video"), None)
            if fallback_vid:
                selected[0] = fallback_vid

    n_cuts = len(selected)
    base_dur = total_frames // n_cuts
    rem = total_frames % n_cuts

    scenes_out: list[dict[str, Any]] = []
    cursor = 0
    last_bg_video = selected[0]["src"]
    last_bg_clip_frames = selected[0]["clip_frames"]

    for idx, asset in enumerate(selected):
        dur_f = base_dur + (1 if idx < rem else 0)
        if idx == n_cuts - 1:
            dur_f = total_frames - cursor
        if asset["media_type"] == "video":
            last_bg_video = asset["src"]
            last_bg_clip_frames = asset["clip_frames"]

        scenes_out.append(
            {
                "id": asset["id"],
                "src": asset["src"],
                "media_type": asset["media_type"],
                "background_video": asset["src"] if asset["media_type"] == "video" else last_bg_video,
                "background_clip_frames": asset["clip_frames"] if asset["media_type"] == "video" else last_bg_clip_frames,
                "clip_frames": asset["clip_frames"],
                "start_frame": cursor,
                "end_frame": cursor + dur_f,
            }
        )
        cursor += dur_f

    return scenes_out


def build_shorts_payload(
    curated: list[dict[str, Any]],
    chapters: list[dict[str, Any]],
    clean_words: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
    voice_audio: Path,
    slug: str,
    remotion_dir: Path,
    cta_text: str = DEFAULT_YT_CTA,
    tiktok_cta_text: str = DEFAULT_TIKTOK_CTA,
    tiktok_min_sec: float = MIN_TIKTOK_EXTRA_SEC,
    tiktok_max_sec: float = MAX_TIKTOK_EXTRA_AUDIO_SEC,
    bgm_file: str = "sfx/bgm_retro_synthwave.mp3",
    allow_short_audio: bool = False,
) -> list[dict[str, Any]]:
    """Recorta MP3s individuais via FFmpeg e gera metadados finais validados para Remotion."""
    chap_by_id = {c["id"]: c for c in chapters}
    asset_by_id = {a["id"]: a for a in catalog}

    public_dir = remotion_dir / "public"
    shorts_audio_dir = public_dir / "shorts" / slug
    shorts_audio_dir.mkdir(parents=True, exist_ok=True)

    output_data: list[dict[str, Any]] = []
    yt_idx = 0
    tt_idx = 0

    for idx, item in enumerate(curated, start=1):
        is_tiktok_extra = (
            item.get("slot_type") == "tiktok_extra"
            or str(item.get("id", "")).startswith("tiktok_")
        )
        if is_tiktok_extra:
            tt_idx += 1
            comp_id = f"BearPixelTikTok{tt_idx:02d}"
            short_id = f"{slug}_tiktok_{tt_idx:02d}"
            audio_out = shorts_audio_dir / f"tiktok_{tt_idx:02d}.mp3"
            output_filename = f"{slug}_tiktok_{tt_idx:02d}.mp4"
            slot_type = "tiktok_extra"
            target_platforms = list(item.get("target_platforms") or ["tiktok"])
            slot_min_sec = tiktok_min_sec
            slot_max_sec = tiktok_max_sec
            clean_cta = _sanitize_hook_title(tiktok_cta_text, DEFAULT_TIKTOK_CTA)
            hide_cta_arrow = True
        else:
            yt_idx += 1
            comp_id = f"BearPixelShort{yt_idx:02d}"
            short_id = f"{slug}_short_{yt_idx:02d}"
            audio_out = shorts_audio_dir / f"short_{yt_idx:02d}.mp3"
            output_filename = f"{slug}_short_{yt_idx:02d}.mp4"
            slot_type = "youtube_short"
            target_platforms = list(item.get("target_platforms") or ["youtube", "tiktok"])
            slot_min_sec = MIN_SHORT_SEC
            slot_max_sec = MAX_AUDIO_SEC
            clean_cta = _sanitize_hook_title(cta_text, DEFAULT_YT_CTA)
            hide_cta_arrow = False

        s_cid = max(chapters[0]["id"], min(chapters[-1]["id"], int(item["start_chapter_id"])))
        e_cid = max(s_cid, min(chapters[-1]["id"], int(item["end_chapter_id"])))

        atempo = 1.08
        while e_cid > s_cid and (chap_by_id[e_cid]["end_sec"] - chap_by_id[s_cid]["start_sec"]) / atempo > slot_max_sec:
            e_cid -= 1

        s_ch = chap_by_id[s_cid]
        e_ch = chap_by_id[e_cid]
        prev_words = [w for w in clean_words if w["end"] <= s_ch["start_sec"] - 0.01]
        next_words = [w for w in clean_words if w["start"] >= e_ch["end_sec"] + 0.01]
        prev_end = prev_words[-1]["end"] if prev_words else 0.0
        next_start = next_words[0]["start"] if next_words else float(e_ch["end_sec"]) + 2.0

        start_sec = max(0.0, prev_end + 0.14 if s_ch["start_sec"] > 0.2 else 0.0, float(s_ch["start_sec"]) - 0.12)
        end_sec = min(next_start - 0.06, float(e_ch["end_sec"]) + 0.36)
        raw_dur = end_sec - start_sec
        effective_min = slot_min_sec if raw_dur >= slot_min_sec else MIN_SHORT_SEC
        if raw_dur / atempo < effective_min:
            atempo = 1.0
        if allow_short_audio and raw_dur < 10.0:
            end_sec = min(next_start, start_sec + max(raw_dur, 6.0))

        expected_out = max(0.5, (end_sec - start_sec) / atempo)
        fade_start = max(0.2, expected_out - 0.12)
        af_parts = [
            "highpass=f=75",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            f"afade=t=out:st={fade_start:.3f}:d=0.10",
        ]
        if abs(atempo - 1.0) > 0.005:
            af_parts.insert(1, f"atempo={atempo:.4f}")

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{start_sec:.3f}",
                "-to",
                f"{end_sec:.3f}",
                "-i",
                str(voice_audio),
                "-af",
                ",".join(af_parts),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                str(audio_out),
            ],
            check=True,
        )

        audio_dur = ffprobe_audio_duration(audio_out)
        short_words: list[dict[str, Any]] = []
        raw_slice = [w for w in clean_words if w["start"] >= s_ch["start_sec"] - 0.05 and w["end"] <= e_ch["end_sec"] + 0.05]
        for w in raw_slice:
            ws_rel = max(0.0, (w["start"] - start_sec) / atempo)
            we_rel = max(ws_rel + 0.05, (w["end"] - start_sec) / atempo)
            sf = max(0, int(round(ws_rel * FPS)))
            ef = max(sf + 2, int(round(we_rel * FPS)))
            short_words.append({"word": w["word"], "start_frame": sf, "end_frame": ef})

        last_word_frame = short_words[-1]["end_frame"] if short_words else int(math.ceil(audio_dur * FPS))
        total_frames = max(int(math.ceil(audio_dur * FPS)), last_word_frame) + END_BREATH_FRAMES

        preferred: list[tuple[dict[str, Any], float]] = []
        for sc in item.get("scenes", []):
            aid = sc.get("asset_id")
            if aid in asset_by_id:
                preferred.append((asset_by_id[aid], float(sc.get("weight", 3.5))))
        if len(preferred) < 8:
            for a in _rank_assets_for_window(catalog, start_sec, end_sec):
                preferred.append((a, 3.8))

        scenes_out = build_timed_scenes(total_frames, preferred, catalog)
        hook_title = _sanitize_hook_title(item.get("hook_title", ""), f"SEGREDO #{idx}")

        rel_audio = str(audio_out.relative_to(public_dir)).replace("\\", "/")
        output_data.append(
            {
                "id": short_id,
                "compositionId": comp_id,
                "slot_type": slot_type,
                "target_platforms": target_platforms,
                "hide_cta_arrow": hide_cta_arrow,
                "output_filename": output_filename,
                "hook_title": hook_title,
                "cta_text": clean_cta,
                "bgm_file": bgm_file,
                "audio_file": rel_audio,
                "audio_duration_sec": round(audio_dur, 3),
                "total_frames": total_frames,
                "duration_sec": round(total_frames / FPS, 2),
                "atempo": atempo,
                "source_range_sec": [round(start_sec, 2), round(end_sec, 2)],
                "scenes": scenes_out,
                "words": short_words,
            }
        )
        print(
            f"  ✅ {comp_id} ({short_id} | {slot_type}): '{hook_title}' | {total_frames/FPS:.2f}s ({total_frames}f) | {len(scenes_out)} cenas | {len(short_words)} palavras"
        )

    return output_data


def _build_default_cut_caption(hook_title: str, slot_type: str, topic_hint: str = "") -> str:
    topic_clean = re.sub(r"\s+", " ", topic_hint.strip())
    topic_tag = ""
    if topic_clean:
        alnum = re.sub(r"[^a-zA-Z0-9]", "", topic_clean.lower())
        if alnum and alnum not in {"bearpixel", "bearpixelbr", "latest"}:
            topic_tag = f" #{alnum[:24]}"
    cta_line = (
        "Assista ao documentário completo no YouTube (@bearpixelbr)!"
        if slot_type == "tiktok_extra"
        else "Curte e segue @bear.pixel para mais engenharia retrô!"
    )
    return f"{hook_title}\n\n{cta_line}\n\n#retrogaming #gamesbrasil #videogames #curiosidades #bearpixelbr{topic_tag}"


def build_tiktok_buffer_manifest(
    shorts_data: list[dict[str, Any]],
    slug: str,
    remotion_dir: Path,
    topic_hint: str = "",
) -> dict[str, Any]:
    """Gera manifesto estruturado com os 5 cortes (3 Shorts YT + 2 Extras TikTok) para buffer_publisher.py."""
    out_dir = remotion_dir / "out/shorts"
    repo_root = remotion_dir.parent
    cuts: list[dict[str, Any]] = []
    for entry in shorts_data:
        platforms = entry.get("target_platforms") or ["youtube", "tiktok"]
        if "tiktok" not in platforms:
            continue
        out_name = entry.get("output_filename") or f"{entry['id']}.mp4"
        mp4_path = out_dir / out_name
        try:
            rel_video = str(mp4_path.relative_to(repo_root)).replace("\\", "/")
        except ValueError:
            rel_video = str(mp4_path)
        slot_type = entry.get("slot_type", "youtube_short")
        cuts.append(
            {
                "id": entry["id"],
                "compositionId": entry["compositionId"],
                "slot_type": slot_type,
                "target_platforms": platforms,
                "hook_title": entry["hook_title"],
                "duration_sec": entry.get("duration_sec"),
                "video_file": rel_video,
                "caption": _build_default_cut_caption(entry["hook_title"], slot_type, topic_hint),
            }
        )
    return {
        "slug": slug,
        "topic": topic_hint or slug,
        "total_cuts": len(cuts),
        "youtube_shorts_count": sum(1 for c in cuts if c["slot_type"] == "youtube_short"),
        "tiktok_extras_count": sum(1 for c in cuts if c["slot_type"] == "tiktok_extra"),
        "cuts": cuts,
    }


def render_and_audit_shorts(
    shorts_data: list[dict[str, Any]],
    slug: str,
    remotion_dir: Path,
    toolkit_dir: Path,
    render: bool = True,
    audit: bool = True,
    strict_audit: bool = False,
) -> list[Path]:
    """Faz bundle único no Remotion, renderiza os cortes em out/shorts/ e roda rea_bridge.py audit."""
    rendered: list[Path] = []
    if render:
        out_dir = remotion_dir / "out/shorts"
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"📦 Bundling Remotion Studio para render dos {len(shorts_data)} cortes verticais...")
        subprocess.run(["npx", "remotion", "bundle"], cwd=remotion_dir, check=True)
        for item in shorts_data:
            comp_id = item["compositionId"]
            out_name = item.get("output_filename") or f"{item['id']}.mp4"
            out_mp4 = out_dir / out_name
            print(f"🎬 Renderizando {comp_id} -> {out_mp4.relative_to(REPO_ROOT)}...")
            subprocess.run(
                ["npx", "remotion", "render", "build/", comp_id, str(out_mp4)],
                cwd=remotion_dir,
                check=True,
            )
            rendered.append(out_mp4)

    if audit and rendered:
        bridge = toolkit_dir / "rea_bridge.py"
        if bridge.exists():
            for mp4 in rendered:
                cmd = [sys.executable, str(bridge), "audit", "--fresh", "--profile", "9:16", str(mp4)]
                if strict_audit:
                    cmd.append("--strict")
                print(f"🔍 Auditando 9:16 Safe Zones em {mp4.name}...")
                subprocess.run(cmd, cwd=REPO_ROOT, check=strict_audit)
    return rendered


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera 5 cortes verticais 9:16 Bear Pixel (3 YouTube Shorts + 2 extras TikTok)."
    )
    parser.add_argument("--video", type=Path, help="Vídeo final 16:9 renderizado (.mp4)")
    parser.add_argument("--slug", help="Identificador curto do projeto (padrão: nome do vídeo)")
    parser.add_argument("--audio", type=Path, help="Áudio limpo da narração (.mp3/.wav)")
    parser.add_argument("--captions", type=Path, help="JSON de transcrição palavra-por-palavra")
    parser.add_argument("--broll-dir", type=Path, help="Pasta específica de B-Rolls (padrão: public/broll)")
    parser.add_argument("--timeline", type=Path, default=REMOTION_DIR / "src/broll-timeline.json")
    parser.add_argument("--topic", default="", help="Contexto/título do vídeo para curadoria")
    parser.add_argument("--yt-shorts", type=int, default=DEFAULT_YT_SHORTS, help="Quantidade de YouTube Shorts (padrão: 3)")
    parser.add_argument("--tiktok-extras", type=int, default=DEFAULT_TIKTOK_EXTRAS, help="Quantidade de cortes extras para TikTok (padrão: 2)")
    parser.add_argument("--cta-text", default=DEFAULT_YT_CTA)
    parser.add_argument("--tiktok-cta-text", default=DEFAULT_TIKTOK_CTA)
    parser.add_argument("--tiktok-min-sec", type=float, default=MIN_TIKTOK_EXTRA_SEC)
    parser.add_argument("--tiktok-max-sec", type=float, default=MAX_TIKTOK_EXTRA_AUDIO_SEC)
    parser.add_argument("--bgm", default="sfx/bgm_retro_synthwave.mp3")
    parser.add_argument("--no-ai", action="store_true", help="Usa seleção heurística sem chamar OpenRouter")
    parser.add_argument("--sanitize-crop", action="store_true", help="Detecta/remove bordas pretas nos subclipes")
    parser.add_argument("--render", action="store_true", help="Renderiza BearPixelShort01..03 e BearPixelTikTok01..02 em out/shorts/")
    parser.add_argument("--audit", action="store_true", help="Executa rea_bridge.py audit --profile 9:16 após render")
    parser.add_argument("--strict-audit", action="store_true", help="Retorna erro caso alguma Safe Zone 9:16 falhe")
    parser.add_argument("--allow-short-audio", action="store_true", help="Permite áudios curtos (<35s) em testes")
    parser.add_argument("--remotion-dir", type=Path, default=REMOTION_DIR)
    args = parser.parse_args(argv)

    _load_env_file(REPO_ROOT / ".env")
    _load_env_file(TOOLKIT_DIR / ".env")

    remotion_dir = args.remotion_dir.resolve()
    slug = slugify(args.slug or (args.video.stem if args.video else "latest"))
    clips_dir = remotion_dir / "public/shorts" / slug / "clips"

    audio_path, clean_words = resolve_voice_and_captions(
        remotion_dir=remotion_dir,
        toolkit_dir=TOOLKIT_DIR,
        public_shorts_dir=remotion_dir / "public/shorts" / slug,
        video_path=args.video.resolve() if args.video else None,
        audio_arg=args.audio.resolve() if args.audio else None,
        captions_arg=args.captions.resolve() if args.captions else None,
    )
    chapters = build_sentence_chapters_from_words(clean_words)

    raw_catalog = discover_broll_catalog(
        remotion_dir=remotion_dir,
        broll_dir=args.broll_dir.resolve() if args.broll_dir else None,
        timeline_path=args.timeline.resolve() if args.timeline else None,
        video_path=args.video.resolve() if args.video else None,
        clips_out_dir=clips_dir,
    )
    catalog = split_or_extend_unique_video_clips(
        raw_catalog,
        public_dir=remotion_dir / "public",
        clips_out_dir=clips_dir,
        sanitize_crop=args.sanitize_crop,
    )

    curated: list[dict[str, Any]] | None = None
    if not args.no_ai:
        try:
            curated = curate_shorts_openrouter(
                chapters,
                catalog,
                topic_hint=args.topic or slug,
                yt_count=args.yt_shorts,
                tiktok_extra_count=args.tiktok_extras,
            )
        except Exception as exc:
            print(f"⚠️ Curadoria via OpenRouter indisponível ({exc}); aplicando modo heurístico...")
    if not curated:
        curated = curate_shorts_heuristic(
            chapters,
            catalog,
            topic_hint=args.topic or slug,
            yt_count=args.yt_shorts,
            tiktok_extra_count=args.tiktok_extras,
        )

    shorts_data = build_shorts_payload(
        curated=curated,
        chapters=chapters,
        clean_words=clean_words,
        catalog=catalog,
        voice_audio=audio_path,
        slug=slug,
        remotion_dir=remotion_dir,
        cta_text=args.cta_text,
        tiktok_cta_text=args.tiktok_cta_text,
        tiktok_min_sec=args.tiktok_min_sec,
        tiktok_max_sec=args.tiktok_max_sec,
        bgm_file=args.bgm,
        allow_short_audio=args.allow_short_audio,
    )

    payload_text = json.dumps(shorts_data, indent=2, ensure_ascii=False)
    main_json = remotion_dir / "src/shorts-data.json"
    archive_json = remotion_dir / "out/shorts" / slug / "shorts-data.json"
    manifest_json = remotion_dir / "out/shorts" / slug / "tiktok-buffer-manifest.json"
    main_json.parent.mkdir(parents=True, exist_ok=True)
    archive_json.parent.mkdir(parents=True, exist_ok=True)
    main_json.write_text(payload_text, encoding="utf-8")
    archive_json.write_text(payload_text, encoding="utf-8")

    manifest = build_tiktok_buffer_manifest(
        shorts_data=shorts_data,
        slug=slug,
        remotion_dir=remotion_dir,
        topic_hint=args.topic or slug,
    )
    manifest_json.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"🚀 Metadados salvos em {main_json}, {archive_json} e manifesto TikTok em {manifest_json}")

    render_and_audit_shorts(
        shorts_data=shorts_data,
        slug=slug,
        remotion_dir=remotion_dir,
        toolkit_dir=TOOLKIT_DIR,
        render=args.render,
        audit=args.audit or args.strict_audit,
        strict_audit=args.strict_audit,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
