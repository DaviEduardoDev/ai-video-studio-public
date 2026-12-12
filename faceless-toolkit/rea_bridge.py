#!/usr/bin/env python3
"""Ponte de integração entre rea-video, faceless-toolkit e remotion-studio.

Conecta a análise/engenharia reversa do ``rea-video`` aos pipelines e composições
do ``ai-video-studio``:

- ``decompose``: executa ``rea-video decompose`` herdando ``OPENROUTER_API_KEY`` do ``.env`` raiz.
- ``to-remotion``: converte ``breakdown.json`` + ``packaging/timeline.json`` + SRT em
  ``broll-timeline.json``, ``captions.json``, ``video-meta.json`` e ``REMAKE_BLUEPRINT.md``.
- ``audit``: audita vídeos renderizados (pacing, gancho nos 3s iniciais, áudio/beat-sync e
  Safe Zones 9:16 de Reels/TikTok/Shorts definidos em ``remotion-ad-director``).
- ``beat-snap``: extrai BPM/batidas musicais via ``rea_video.audio`` e alinha cortes do
  ``broll-timeline.json`` às batidas sem criar lacunas nem alterar ``total_frames``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

TOOLKIT_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLKIT_DIR.parent
REA_DIR = REPO_ROOT / "rea-video"
REMOTION_DIR = REPO_ROOT / "remotion-studio"

if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

from auto_broll_director import ensure_standard_cta_overlay, sanitize_no_double_slash

MOTION_CYCLE = ("zoom-in", "zoom-out", "pan-right", "pan-left")
DEFAULT_OPENROUTER_VLM_URL = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_VLM_MODEL = "google/gemini-2.5-flash"

# Referência 1080x1920 documentada em .opencode/skills/remotion-ad-director/SKILL.md
SAFE_TOP_PX = 110.0
SAFE_BOTTOM_Y_PX = 1620.0
SAFE_RIGHT_X_PX = 960.0
SAFE_RIGHT_START_Y_PX = 960.0

SRT_TIME_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip()).strip("-.").lower()
    return cleaned or "reference"


def resolve_rea_python(rea_dir: Path = REA_DIR) -> str:
    """Retorna o executável Python do virtualenv do rea-video, com fallback para sys.executable."""
    candidate = rea_dir / ".venv" / "bin" / "python"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return sys.executable


def resolve_rea_cli(rea_dir: Path = REA_DIR) -> list[str]:
    """Retorna o prefixo de comando para chamar o CLI rea-video."""
    venv_cli = rea_dir / ".venv" / "bin" / "rea-video"
    if venv_cli.is_file() and os.access(venv_cli, os.X_OK):
        return [str(venv_cli)]
    which_cli = shutil.which("rea-video")
    if which_cli:
        return [which_cli]
    return [resolve_rea_python(rea_dir), "-m", "rea_video.cli"]


def parse_env_file(env_path: Path) -> dict[str, str]:
    """Lê pares KEY=VALUE de um arquivo .env sem mutar o ambiente do processo atual."""
    parsed: dict[str, str] = {}
    if not env_path.is_file():
        return parsed
    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            parsed[key] = val
    return parsed


def build_rea_env(
    base_env: Mapping[str, str] | None = None,
    repo_root: Path = REPO_ROOT,
    enable_vlm_openrouter: bool = True,
) -> dict[str, str]:
    """Monta ambiente para subprocessos do rea-video herdando OPENROUTER_API_KEY quando REA_VLM_* falta."""
    env = dict(os.environ if base_env is None else base_env)
    for key, val in parse_env_file(repo_root / ".env").items():
        if key not in env or not env[key].strip():
            env[key] = val

    openrouter_key = env.get("OPENROUTER_API_KEY", "").strip()
    valid_openrouter = bool(openrouter_key and openrouter_key != "COLE_SUA_CHAVE_AQUI")
    if enable_vlm_openrouter and not env.get("REA_VLM_API_KEY", "").strip() and valid_openrouter:
        env["REA_VLM_API_KEY"] = openrouter_key
        env.setdefault("REA_VLM_BASE_URL", DEFAULT_OPENROUTER_VLM_URL)
        env.setdefault("REA_VLM_MEDIA", "frames")
        env.setdefault("REA_VLM_MODEL", DEFAULT_OPENROUTER_VLM_MODEL)
    return env


def resolve_breakdown_and_dir(target: Path) -> tuple[dict[str, Any], Path, dict[str, Any], str]:
    """Carrega breakdown.json, timeline.json e subtitles.srt a partir de arquivo ou diretório."""
    resolved = target.resolve()
    if resolved.is_dir():
        out_dir = resolved
        breakdown_path = out_dir / "breakdown.json"
    else:
        breakdown_path = resolved
        out_dir = breakdown_path.parent

    if not breakdown_path.is_file():
        raise FileNotFoundError(f"breakdown.json não encontrado em: {breakdown_path}")

    breakdown = json.loads(breakdown_path.read_text(encoding="utf-8"))
    timeline_path = out_dir / "packaging" / "timeline.json"
    timeline_pack = (
        json.loads(timeline_path.read_text(encoding="utf-8"))
        if timeline_path.is_file()
        else {}
    )
    srt_path = out_dir / "packaging" / "subtitles.srt"
    srt_text = srt_path.read_text(encoding="utf-8") if srt_path.is_file() else ""
    return breakdown, out_dir, timeline_pack, srt_text


def display_dimensions(source: Mapping[str, Any]) -> tuple[int, int]:
    """Calcula largura x altura exibida considerando metadado de rotação (90/270)."""
    width = int(source.get("width") or 1920)
    height = int(source.get("height") or 1080)
    rotation = int(source.get("rotation") or 0) % 360
    if rotation in (90, 270):
        return height, width
    return width, height


def map_camera_to_motion(shot: Mapping[str, Any], index: int) -> tuple[str, str]:
    """Converte métricas de câmera do rea-video para presets `motion` do Remotion."""
    feats = shot.get("features") or {}
    camera = str(feats.get("camera") or "").lower()
    zoom_per_s = float(feats.get("zoom_per_s") or 0.0)
    pan_px_per_s = float(feats.get("pan_px_per_s") or 0.0)
    pan_deg = feats.get("pan_dir_deg")

    if camera == "zoom_in" or zoom_per_s > 0.015:
        return "zoom-in", f"rea_camera:{camera or 'zoom_in'}({zoom_per_s:+.3f}/s)"
    if camera == "zoom_out" or zoom_per_s < -0.015:
        return "zoom-out", f"rea_camera:{camera or 'zoom_out'}({zoom_per_s:+.3f}/s)"
    if camera == "pan" or pan_px_per_s > 12.0:
        if pan_deg is not None:
            deg = ((float(pan_deg) + 180.0) % 360.0) - 180.0
            motion = "pan-right" if -90.0 <= deg <= 90.0 else "pan-left"
        else:
            motion = "pan-right" if index % 2 == 0 else "pan-left"
        return motion, f"rea_camera:{camera or 'pan'}({pan_px_per_s:.1f}px/s)"

    fallback = MOTION_CYCLE[index % len(MOTION_CYCLE)]
    return fallback, f"rea_camera:{camera or 'static'}->subtle_{fallback}"


def map_transition_in(shot: Mapping[str, Any]) -> str:
    """Mapeia transição detectada pelo rea-video para valores simples de timeline Remotion."""
    trans = shot.get("transition") or {}
    raw = str(trans.get("type") or shot.get("transition_in") or "cut").lower()
    if any(tok in raw for tok in ("dissolve", "fade", "mix")):
        return "crossfade"
    if "wipe" in raw:
        return "wipe"
    if "slide" in raw or "push" in raw:
        return "slide"
    return "cut"


def _normalize_production_mix(raw_mix: Any) -> dict[str, float]:
    """Normaliza `summary.production_mix` (lista oficial do rea-video ou dict) em {label: ratio}."""
    if isinstance(raw_mix, Mapping):
        return {str(k): float(v or 0.0) for k, v in raw_mix.items()}
    if isinstance(raw_mix, list):
        out: dict[str, float] = {}
        for item in raw_mix:
            if not isinstance(item, Mapping):
                continue
            label = str(item.get("label") or "").strip()
            if label:
                out[label] = float(item.get("ratio") or 0.0)
        return out
    return {}


def recommend_composition(
    breakdown: Mapping[str, Any],
    timeline_pack: Mapping[str, Any],
) -> dict[str, Any]:
    """Sugere a composição do Remotion Studio mais aderente ao vídeo analisado."""
    src = breakdown.get("source") or {}
    disp_w, disp_h = display_dimensions(src)
    is_portrait = disp_h > disp_w

    shots = breakdown.get("shots") or []
    summary = breakdown.get("summary") or {}
    mix = _normalize_production_mix(summary.get("production_mix"))
    text_cues = timeline_pack.get("text") or (breakdown.get("packaging") or {}).get("text_cues") or []
    has_subtitles = any(c.get("kind") == "subtitle" for c in text_cues)
    avg_shot_s = float(summary.get("avg_shot_s") or 0.0)
    code_ratio = mix.get("code_render", 0.0) + mix.get("screen_capture", 0.0)

    if is_portrait:
        comp = "FacelessShort"
        reason = "Formato vertical 9:16 orientado a narrativa/legendas por palavra e B-roll."
        return {
            "composition": comp,
            "aspect_ratio": "9:16",
            "width": disp_w,
            "height": disp_h,
            "reason": reason,
        }

    still_ratio = mix.get("still", 0.0)
    has_countdown = any(
        c.get("kind") == "counter" or re.search(r"#\d+\b|\btop\s*\d+", str(c.get("text", "")), re.I)
        for c in text_cues
    )
    if has_countdown or (len(shots) > 0 and still_ratio >= 0.35 and avg_shot_s >= 3.5):
        comp = "BearPixelCountdown"
        reason = "Formato 16:9 com estrutura de lista/contagem ou predominância de quadros/stills."
    else:
        comp = "NomadArchiveEssay"
        reason = "Formato horizontal 16:9 em ritmo documental/ensaio visual contínuo."

    return {
        "composition": comp,
        "aspect_ratio": "16:9",
        "width": disp_w,
        "height": disp_h,
        "reason": reason,
    }


def _srt_timestamp_to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _distribute_words_in_span(text: str, t0: float, t1: float) -> list[dict[str, Any]]:
    words = [w for w in re.split(r"\s+", text.replace("/", " ").strip()) if w]
    if not words:
        return []
    span = max(0.05, t1 - t0)
    weights = [max(1, len(re.sub(r"[^\w]+", "", w))) for w in words]
    total_w = sum(weights)
    cursor = t0
    out: list[dict[str, Any]] = []
    for idx, (word, weight) in enumerate(zip(words, weights)):
        word_dur = span * (weight / total_w) if idx < len(words) - 1 else max(0.02, t1 - cursor)
        end = min(t1, cursor + word_dur) if idx < len(words) - 1 else max(cursor + 0.02, t1)
        out.append({"word": word, "start": round(cursor, 3), "end": round(end, 3)})
        cursor = end
    return out


def parse_srt_to_word_timings(srt_text: str) -> list[dict[str, Any]]:
    """Converte texto SRT no formato WordTiming[] esperado por FacelessShort.tsx."""
    if not srt_text.strip():
        return []
    blocks = re.split(r"\r?\n\s*\r?\n", srt_text.strip())
    timings: list[dict[str, Any]] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        match = None
        text_lines: list[str] = []
        for idx, line in enumerate(lines):
            m = SRT_TIME_RE.search(line)
            if m:
                match = m
                text_lines = lines[idx + 1 :]
                break
        if not match or not text_lines:
            continue
        t0 = _srt_timestamp_to_seconds(*match.groups()[:4])
        t1 = _srt_timestamp_to_seconds(*match.groups()[4:])
        timings.extend(_distribute_words_in_span(" ".join(text_lines), t0, max(t0 + 0.05, t1)))
    return timings


def cues_to_word_timings(text_cues: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Fallback: deriva WordTiming[] a partir das text_cues de legenda do packaging."""
    timings: list[dict[str, Any]] = []
    subs = [c for c in text_cues if c.get("kind") == "subtitle" and c.get("text")]
    for cue in sorted(subs, key=lambda c: float(c.get("t0") or 0.0)):
        t0 = float(cue.get("t0") or 0.0)
        t1 = max(t0 + 0.05, float(cue.get("t1") or t0 + 0.5))
        timings.extend(_distribute_words_in_span(str(cue["text"]), t0, t1))
    return timings


def _shot_overlay_label(shot: Mapping[str, Any], text_cues: list[Mapping[str, Any]]) -> str:
    s_t0 = float(shot.get("start") or 0.0)
    s_t1 = float(shot.get("end") or s_t0)
    hits = [
        str(c.get("text", "")).strip()
        for c in text_cues
        if c.get("kind") in ("title", "huazi", "counter", "label")
        and not c.get("part_of_picture")
        and float(c.get("t0") or 0.0) < s_t1
        and float(c.get("t1") or 0.0) > s_t0
    ]
    return " | ".join(h for h in hits if h)[:120]


def _shot_production_route(label: str) -> str:
    if label in ("code_render", "still"):
        return "remotion_tsx"
    if label == "screen_capture":
        return "screen_record"
    if label in ("ai_video", "cg_3d", "anim_2d"):
        return "ai_video_or_manim"
    return "broll_stock_or_filming"


def _build_remotion_clips(
    shots: list[Mapping[str, Any]],
    text_cues: list[Mapping[str, Any]],
    total_frames: int,
    fps: int,
    slug: str,
) -> list[dict[str, Any]]:
    """Constrói timeline contígua de BRollClip compatível com remotion-studio."""
    if not shots:
        return []

    clips: list[dict[str, Any]] = []
    cursor_frame = 0
    for idx, shot in enumerate(shots):
        is_last = idx == len(shots) - 1
        end_s = float(shot.get("end") or 0.0)
        end_frame = total_frames if is_last else max(cursor_frame + 1, int(round(end_s * fps)))
        if not is_last:
            remaining_shots = len(shots) - 1 - idx
            end_frame = min(end_frame, total_frames - remaining_shots)
        dur_frames = max(1, end_frame - cursor_frame)

        base = shot.get("base") or {}
        label = str(base.get("label") or "unknown")
        motion, cam_effect = map_camera_to_motion(shot, idx)
        shot_id = str(shot.get("id") or f"shot_{idx + 1:03d}")
        ext = "jpg" if label == "still" else "mp4"

        clip: dict[str, Any] = {
            "id": shot_id,
            "src": f"broll/{slug}_{shot_id}.{ext}",
            "type": "image" if label == "still" else "video",
            "layer": "background",
            "startFrame": cursor_frame,
            "durationInFrames": dur_frames,
            "motion": motion,
            "camera_effect": cam_effect,
            "media_type": label,
            "transition": map_transition_in(shot),
            "production_route": _shot_production_route(label),
            "total_frames": total_frames,
        }
        caption_lbl = _shot_overlay_label(shot, text_cues)
        if caption_lbl:
            clip["caption_label"] = caption_lbl
        beats_info = shot.get("beats") or {}
        if beats_info:
            clip["beat_synced"] = bool(beats_info.get("cuts_on_beat") or beats_info.get("on_beat"))
        clips.append(clip)
        cursor_frame += dur_frames

    return clips


def _export_reference_assets(
    out_dir: Path,
    slug: str,
    public_ref_root: Path,
) -> list[str]:
    """Copia stems de áudio gerados pelo rea-video para remotion-studio/public/reference/<slug>/."""
    exported: list[str] = []
    stems_dir = out_dir / "stems"
    if not stems_dir.is_dir():
        return exported

    dest_stems = public_ref_root / slug / "stems"
    dest_stems.mkdir(parents=True, exist_ok=True)
    for wav in sorted(stems_dir.glob("*.wav")):
        target = dest_stems / wav.name
        shutil.copy2(wav, target)
        exported.append(f"reference/{slug}/stems/{wav.name}")
    return exported


def render_blueprint_markdown(blueprint: Mapping[str, Any]) -> str:
    """Gera documento Markdown acionável para recriar a edição no Remotion Studio."""
    meta = blueprint.get("video_meta") or {}
    rec = blueprint.get("recommendation") or {}
    summary = blueprint.get("summary") or {}

    lines = [
        f"# Remake Blueprint — {blueprint.get('source_filename', 'referência')}",
        "",
        "## 1. Visão Geral e Composição Recomendada",
        f"- **Composição Remotion sugerida**: `{rec.get('composition')}` ({rec.get('aspect_ratio')}, {meta.get('width')}x{meta.get('height')} @ {meta.get('fps')}fps)",
        f"- **Motivo**: {rec.get('reason')}",
        f"- **Duração**: {meta.get('durationInSeconds')}s ({meta.get('durationInFrames')} frames)",
        f"- **Cenas**: {summary.get('shots')} | **Média por cena**: {summary.get('avg_shot_s')}s | **Ritmo**: {summary.get('cuts_per_min')} cortes/min",
        f"- **BPM**: {meta.get('bpm') or 'N/A'} | **Tom**: {meta.get('musicalKey') or 'N/A'} | **Edição no beat**: {meta.get('beatSyncedEdit')}",
        "",
        "## 2. Mix de Produção (rea-video)",
    ]
    for label, ratio in sorted(
        _normalize_production_mix(summary.get("production_mix")).items(),
        key=lambda kv: -kv[1],
    ):
        lines.append(f"- `{label}`: {ratio * 100:.1f}%")

    lines.extend([
        "",
        "## 3. Decupagem Cena a Cena",
        "| Shot | Tempo (s) | Tipo (rea-video) | Rota no Studio | Motion Remotion | Transição | Overlay / Notas |",
        "|------|-----------|------------------|----------------|-----------------|-----------|-----------------|",
    ])
    for s in blueprint.get("shots") or []:
        overlay = (s.get("overlay_text") or "").replace("|", "/").replace("\n", " ")[:48]
        lines.append(
            f"| `{s['id']}` | {s['t0']:.2f}–{s['t1']:.2f} ({s['duration_s']:.2f}s) | `{s['label']}` | `{s['production_route']}` | `{s['motion']}` | `{s['transition']}` | {overlay} |"
        )

    sfx_list = blueprint.get("sfx") or []
    if sfx_list:
        lines.extend(["", "## 4. Eventos de SFX Detectados"])
        for ev in sfx_list[:25]:
            lines.append(
                f"- `{float(ev.get('t') or 0.0):.2f}s` [{ev.get('type', 'sfx')}]: {ev.get('description') or ev.get('on') or 'evento sonoro'}"
            )

    exported = blueprint.get("exported_assets") or []
    if exported:
        lines.extend(["", "## 5. Stems Copiados para `remotion-studio/public/`"])
        for rel in exported:
            lines.append(f"- `{rel}`")

    lines.append("")
    return "\n".join(lines)


def convert_breakdown_to_remotion(
    target: Path,
    *,
    style: str = "auto",
    fps: int = 30,
    include_cta: bool = False,
    export_assets: bool = False,
    asset_slug: str | None = None,
    public_ref_root: Path | None = None,
) -> dict[str, Any]:
    """Converte saída do rea-video em artefatos estruturados compatíveis com remotion-studio."""
    breakdown, out_dir, timeline_pack, srt_text = resolve_breakdown_and_dir(target)
    src = breakdown.get("source") or {}
    disp_w, disp_h = display_dimensions(src)
    duration_s = float(src.get("duration") or (breakdown.get("summary") or {}).get("duration") or 0.0)
    if duration_s <= 0 and breakdown.get("shots"):
        duration_s = float(breakdown["shots"][-1].get("end") or 0.0)
    total_frames = max(1, int(round(duration_s * fps)))

    text_cues = (
        timeline_pack.get("text")
        or (breakdown.get("packaging") or {}).get("text_cues")
        or []
    )
    recommendation = recommend_composition(breakdown, timeline_pack)
    chosen_style = recommendation["composition"] if style == "auto" else style
    slug = _slugify(asset_slug or Path(str(src.get("filename") or out_dir.name)).stem)

    shots = breakdown.get("shots") or []
    bg_clips = _build_remotion_clips(shots, text_cues, total_frames, fps, slug)
    broll_timeline = list(bg_clips)
    if include_cta or chosen_style == "BearPixelCountdown":
        broll_timeline = ensure_standard_cta_overlay(
            broll_timeline, total_frames, composition_style=chosen_style
        )
    broll_timeline = sanitize_no_double_slash(broll_timeline)

    captions = parse_srt_to_word_timings(srt_text)
    if not captions:
        captions = cues_to_word_timings(text_cues)

    audio = breakdown.get("audio") or {}
    music = audio.get("music") or {}
    key = music.get("key") or {}
    musical_key = (
        f"{key['tonic']} {key['mode']}".strip()
        if isinstance(key, Mapping) and key.get("tonic")
        else None
    )
    video_meta = {
        "durationInSeconds": round(duration_s, 3),
        "durationInFrames": total_frames,
        "fps": fps,
        "width": disp_w,
        "height": disp_h,
        "source_video": src.get("filename"),
        "bpm": music.get("tempo_bpm"),
        "musicalKey": musical_key,
        "beatTimes": list(music.get("beats") or []),
        "beatSyncedEdit": audio.get("beat_synced_edit"),
    }

    exported_assets = (
        _export_reference_assets(
            out_dir,
            slug,
            public_ref_root or (REMOTION_DIR / "public" / "reference"),
        )
        if export_assets
        else []
    )

    cuts_per_min = round((max(0, len(shots) - 1) / duration_s) * 60.0, 1) if duration_s > 0 else 0.0
    raw_summary = breakdown.get("summary") or {}
    blueprint_shots = []
    for idx, shot in enumerate(shots):
        clip = bg_clips[idx] if idx < len(bg_clips) else {}
        vlm = shot.get("vlm") or {}
        rep = shot.get("replication") or {}
        blueprint_shots.append({
            "id": shot.get("id") or f"shot_{idx + 1:03d}",
            "t0": round(float(shot.get("start") or 0.0), 3),
            "t1": round(float(shot.get("end") or 0.0), 3),
            "duration_s": round(float(shot.get("duration") or 0.0), 3),
            "label": (shot.get("base") or {}).get("label") or "unknown",
            "production_route": clip.get("production_route", "broll_stock_or_filming"),
            "motion": clip.get("motion", MOTION_CYCLE[idx % 4]),
            "transition": clip.get("transition", "cut"),
            "overlay_text": clip.get("caption_label", ""),
            "vlm_summary": vlm.get("summary") or vlm.get("description") or "",
            "remake_prompt": rep.get("prompt") or "",
        })

    sfx_list = timeline_pack.get("sfx") or (breakdown.get("audio_plan") or {}).get("sfx_merged") or []
    editing_blueprint = {
        "source_filename": src.get("filename") or out_dir.name,
        "recommendation": {**recommendation, "selected_style": chosen_style},
        "video_meta": video_meta,
        "summary": {
            "verdict": raw_summary.get("verdict"),
            "shots": len(shots),
            "avg_shot_s": raw_summary.get("avg_shot_s"),
            "cuts_per_min": cuts_per_min,
            "production_mix": _normalize_production_mix(raw_summary.get("production_mix")),
        },
        "shots": blueprint_shots,
        "overlays": text_cues,
        "stickers": timeline_pack.get("stickers") or (breakdown.get("packaging") or {}).get("stickers") or [],
        "sfx": sfx_list,
        "exported_assets": exported_assets,
    }
    return {
        "out_dir": out_dir,
        "broll_timeline": broll_timeline,
        "captions": captions,
        "video_meta": video_meta,
        "editing_blueprint": editing_blueprint,
        "blueprint_markdown": render_blueprint_markdown(editing_blueprint),
    }


def evaluate_safe_zones_9x16(
    text_cues: list[Mapping[str, Any]],
    disp_w: int,
    disp_h: int,
) -> list[dict[str, Any]]:
    """Verifica violações de Safe Zone 9:16 (topo <110px, rodapé >1620px, botões direita)."""
    if disp_w <= 0 or disp_h <= 0 or disp_h <= disp_w:
        return []

    sx = 1080.0 / float(disp_w)
    sy = 1920.0 / float(disp_h)
    violations: list[dict[str, Any]] = []

    for idx, cue in enumerate(text_cues):
        bbox = cue.get("bbox")
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            continue
        if cue.get("part_of_picture"):
            continue
        x, y, w, h = (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
        px0 = x * disp_w * sx
        py0 = y * disp_h * sy
        px1 = (x + w) * disp_w * sx
        py1 = (y + h) * disp_h * sy

        zones: list[str] = []
        if py0 < SAFE_TOP_PX:
            zones.append("top_ui_0_110px")
        if py1 > SAFE_BOTTOM_Y_PX:
            zones.append("bottom_ui_1620_1920px")
        if px1 > SAFE_RIGHT_X_PX and py1 > SAFE_RIGHT_START_Y_PX:
            zones.append("lower_right_icons_960_1080px")

        if zones:
            violations.append({
                "cue_id": cue.get("id") or f"cue_{idx + 1}",
                "kind": cue.get("kind") or "text",
                "t0": round(float(cue.get("t0") or 0.0), 2),
                "t1": round(float(cue.get("t1") or 0.0), 2),
                "text": str(cue.get("text") or "")[:80],
                "zones": zones,
                "pixel_box_1080x1920": [round(px0, 1), round(py0, 1), round(px1, 1), round(py1, 1)],
            })
    return violations


def audit_breakdown(
    breakdown: Mapping[str, Any],
    timeline_pack: Mapping[str, Any] | None = None,
    *,
    profile: str = "auto",
    compare_data: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Audita pacing, gancho inicial, áudio/beat-sync e Safe Zones 9:16 do ai-video-studio."""
    src = breakdown.get("source") or {}
    disp_w, disp_h = display_dimensions(src)
    duration_s = float(src.get("duration") or (breakdown.get("summary") or {}).get("duration") or 0.0)
    shots = list(breakdown.get("shots") or [])
    pack = timeline_pack or {}
    text_cues = list(pack.get("text") or (breakdown.get("packaging") or {}).get("text_cues") or [])

    resolved_profile = (
        ("9:16" if disp_h > disp_w else "16:9") if profile == "auto" else profile
    )

    issues: list[dict[str, Any]] = []

    # 1. Safe Zones (9:16)
    safe_zone_violations: list[dict[str, Any]] = []
    if resolved_profile == "9:16":
        safe_zone_violations = evaluate_safe_zones_9x16(text_cues, disp_w, disp_h)
        for v in safe_zone_violations:
            issues.append({
                "severity": "error",
                "code": "safe_zone_violation",
                "message": (
                    f"[{v['t0']:.1f}-{v['t1']:.1f}s] Texto '{v['text']}' invade Safe Zone 9:16: "
                    + ", ".join(v["zones"])
                ),
                "detail": v,
            })

    # 2. Pacing & Hook nos primeiros 3 segundos
    hook_cuts = sum(1 for s in shots[1:] if float(s.get("start") or 0.0) <= 3.0)
    hook_cues = sum(
        1 for c in text_cues
        if not c.get("part_of_picture") and float(c.get("t0") or 0.0) <= 3.0
    )
    if duration_s > 5.0 and (hook_cuts + hook_cues) == 0:
        issues.append({
            "severity": "warn",
            "code": "weak_3s_hook",
            "message": "Nenhum corte ou overlay detectado nos primeiros 3.0s (risco de retenção no gancho).",
        })

    # 3. Takes excessivamente longos / dead hold
    long_shots: list[dict[str, Any]] = []
    for s in shots:
        dur = float(s.get("duration") or 0.0)
        label = str((s.get("base") or {}).get("label") or "unknown")
        limit = 5.0 if label == "still" else 7.0
        if dur > limit:
            entry = {
                "id": s.get("id"),
                "label": label,
                "t0": round(float(s.get("start") or 0.0), 2),
                "t1": round(float(s.get("end") or 0.0), 2),
                "duration": round(dur, 2),
                "limit": limit,
            }
            long_shots.append(entry)
            issues.append({
                "severity": "warn",
                "code": "long_static_hold",
                "message": f"{entry['id']} ({label}) dura {entry['duration']}s (limite recomendado: {limit}s).",
                "detail": entry,
            })

    # 4. Áudio & sincronia de batida
    audio = breakdown.get("audio") or {}
    music = audio.get("music") or {}
    if src.get("has_audio") is False or audio.get("has_audio") is False:
        issues.append({
            "severity": "error",
            "code": "missing_audio",
            "message": "Vídeo sem trilha de áudio.",
        })
    else:
        silence_ratio = float(audio.get("silence_ratio") or 0.0)
        if silence_ratio > 0.25:
            issues.append({
                "severity": "warn",
                "code": "excessive_silence",
                "message": f"Silêncio excessivo na trilha ({silence_ratio * 100:.1f}% > 25%).",
            })
        peak_dbfs = audio.get("peak_dbfs")
        if peak_dbfs is not None and float(peak_dbfs) > -0.3:
            issues.append({
                "severity": "warn",
                "code": "audio_clipping_risk",
                "message": f"Pico de áudio próximo de 0 dBFS ({float(peak_dbfs):.2f} dBFS; risco de clipping).",
            })
        beat_ratio = audio.get("cuts_on_beat_ratio")
        if music.get("tempo_bpm") and not music.get("no_beat") and beat_ratio is not None and len(shots) >= 4:
            if float(beat_ratio) < 0.2:
                issues.append({
                    "severity": "warn",
                    "code": "low_beat_sync",
                    "message": (
                        f"Música detectada ({music['tempo_bpm']} BPM), mas apenas {float(beat_ratio) * 100:.0f}% "
                        "dos cortes caem na batida (<20%). Considere rodar `rea_bridge.py beat-snap`."
                    ),
                })

    has_errors = any(i["severity"] == "error" for i in issues)
    has_warns = any(i["severity"] == "warn" for i in issues)
    status = "FAIL" if has_errors else ("WARN" if has_warns else "PASS")
    cuts_per_min = round((max(0, len(shots) - 1) / duration_s) * 60.0, 1) if duration_s > 0 else 0.0

    report: dict[str, Any] = {
        "status": status,
        "profile": resolved_profile,
        "metrics": {
            "width": disp_w,
            "height": disp_h,
            "duration_s": round(duration_s, 3),
            "shots": len(shots),
            "avg_shot_s": (breakdown.get("summary") or {}).get("avg_shot_s"),
            "cuts_per_min": cuts_per_min,
            "hook_events_0_3s": hook_cuts + hook_cues,
            "safe_zone_violations": len(safe_zone_violations),
            "long_shots": len(long_shots),
            "bpm": music.get("tempo_bpm"),
            "cuts_on_beat_ratio": audio.get("cuts_on_beat_ratio"),
            "silence_ratio": audio.get("silence_ratio"),
            "peak_dbfs": audio.get("peak_dbfs"),
        },
        "issues": issues,
    }
    if compare_data is not None:
        report["compare"] = compare_data
    return report


def analyze_audio_beats(
    media_path: Path,
    rea_dir: Path = REA_DIR,
) -> dict[str, Any]:
    """Invoca rea_video.audio.analyze_audio usando o Python do ambiente rea-video."""
    py = resolve_rea_python(rea_dir)
    code = (
        "import json, sys; from rea_video.audio import analyze_audio; "
        "res = analyze_audio(sys.argv[1]); print(json.dumps(res, ensure_ascii=False))"
    )
    env = build_rea_env(enable_vlm_openrouter=False)
    env["PYTHONPATH"] = f"{rea_dir}{os.pathsep}{env.get('PYTHONPATH', '')}".rstrip(os.pathsep)
    proc = subprocess.run(
        [py, "-c", code, str(media_path)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Falha ao extrair batidas com rea_video.audio: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _split_timeline_shape(raw: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    if isinstance(raw, dict) and isinstance(raw.get("scenes"), list):
        return [dict(item) for item in raw["scenes"]], raw
    if isinstance(raw, list):
        return [dict(item) for item in raw], None
    raise ValueError("Formato de broll-timeline.json inválido (esperado lista ou {scenes: [...]})")


def snap_timeline_to_beats(
    timeline_raw: Any,
    beats_sec: list[float],
    *,
    fps: int = 30,
    tolerance_s: float = 0.18,
    min_clip_frames: int = 12,
) -> dict[str, Any]:
    """Alinha cortes entre clipes background consecutivos às batidas mais próximas sem criar lacunas."""
    items, container = _split_timeline_shape(timeline_raw)
    bg_indices = [
        idx for idx, clip in enumerate(items)
        if clip.get("layer", "background") == "background"
    ]
    if len(bg_indices) < 2 or not beats_sec:
        total = max((int(c.get("startFrame", 0)) + int(c.get("durationInFrames", 0)) for c in items), default=0)
        return {"timeline": timeline_raw, "snapped_cuts": [], "total_frames": total}

    beat_frames = sorted({max(0, int(round(float(b) * fps))) for b in beats_sec})
    tol_frames = max(1, int(round(tolerance_s * fps)))
    snapped_cuts: list[dict[str, Any]] = []

    for pos in range(len(bg_indices) - 1):
        left = items[bg_indices[pos]]
        right = items[bg_indices[pos + 1]]
        left_start = int(left["startFrame"])
        left_dur = int(left["durationInFrames"])
        right_start = int(right["startFrame"])
        right_dur = int(right["durationInFrames"])

        # Só ajusta fronteiras contíguas para nunca inventar lacunas/sobreposições
        if left_start + left_dur != right_start:
            continue
        cut_frame = right_start
        right_end = right_start + right_dur

        best_beat = min(beat_frames, key=lambda bf: abs(bf - cut_frame))
        delta = best_beat - cut_frame
        if abs(delta) == 0 or abs(delta) > tol_frames:
            continue

        new_left_dur = best_beat - left_start
        new_right_dur = right_end - best_beat
        if new_left_dur < min_clip_frames or new_right_dur < min_clip_frames:
            continue

        left["durationInFrames"] = new_left_dur
        right["startFrame"] = best_beat
        right["durationInFrames"] = new_right_dur
        snapped_cuts.append({
            "left_index": bg_indices[pos],
            "right_index": bg_indices[pos + 1],
            "old_frame": cut_frame,
            "new_frame": best_beat,
            "delta_frames": delta,
        })

    if container is not None:
        out_timeline: Any = {**container, "scenes": items}
        total_frames = int(container.get("total_frames") or max(int(c["startFrame"]) + int(c["durationInFrames"]) for c in items))
    else:
        out_timeline = items
        total_frames = max((int(c["startFrame"]) + int(c["durationInFrames"]) for c in items), default=0)

    return {
        "timeline": sanitize_no_double_slash(out_timeline),
        "snapped_cuts": snapped_cuts,
        "total_frames": total_frames,
    }


def _run_rea_decompose(
    video: Path,
    out_dir: Path,
    *,
    lang: str = "en",
    use_vlm: bool = False,
    no_ocr: bool = False,
    no_packaging: bool = False,
    no_stems: bool = False,
    with_asr: bool = False,
    ocr_lang: str | None = None,
    workers: int = 3,
    rea_dir: Path = REA_DIR,
) -> None:
    cmd = resolve_rea_cli(rea_dir) + [
        "decompose",
        str(video),
        "-o",
        str(out_dir),
        "--lang",
        lang,
        "--workers",
        str(workers),
    ]
    cmd.append("--vlm" if use_vlm else "--no-vlm")
    if no_ocr:
        cmd.append("--no-ocr")
    if no_packaging:
        cmd.append("--no-packaging")
    if no_stems:
        cmd.append("--no-stems")
    if not with_asr:
        cmd.append("--no-asr")
    if ocr_lang:
        cmd.extend(["--ocr-lang", ocr_lang])

    proc = subprocess.run(
        cmd,
        env=build_rea_env(enable_vlm_openrouter=use_vlm),
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"rea-video decompose falhou com código {proc.returncode}")


def _cmd_decompose(args: argparse.Namespace) -> int:
    video = Path(args.video).resolve()
    out_dir = Path(args.out).resolve() if args.out else (REA_DIR / "out" / _slugify(video.stem))
    _run_rea_decompose(
        video,
        out_dir,
        lang=args.lang,
        use_vlm=args.vlm,
        no_ocr=args.no_ocr,
        no_packaging=args.no_packaging,
        no_stems=args.no_stems,
        with_asr=args.with_asr,
        ocr_lang=args.ocr_lang,
        workers=args.workers,
    )
    print(f"[ok] Decomposição salva em: {out_dir}")
    print(f"     - {out_dir / 'VIDEO.md'}")
    print(f"     - {out_dir / 'breakdown.json'}")
    print(f"     - {out_dir / 'report.html'}")
    return 0


def _cmd_to_remotion(args: argparse.Namespace) -> int:
    result = convert_breakdown_to_remotion(
        Path(args.target),
        style=args.style,
        fps=args.fps,
        include_cta=args.include_cta,
        export_assets=args.export_assets,
        asset_slug=args.slug,
    )
    dest_dir = (
        Path(args.out_dir).resolve()
        if args.out_dir
        else (REMOTION_DIR / "src" if args.apply_remotion else result["out_dir"] / "remotion")
    )
    dest_dir.mkdir(parents=True, exist_ok=True)

    (dest_dir / "broll-timeline.json").write_text(
        json.dumps(result["broll_timeline"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (dest_dir / "captions.json").write_text(
        json.dumps(result["captions"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (dest_dir / "video-meta.json").write_text(
        json.dumps(result["video_meta"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (dest_dir / "editing-blueprint.json").write_text(
        json.dumps(result["editing_blueprint"], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (dest_dir / "REMAKE_BLUEPRINT.md").write_text(
        result["blueprint_markdown"],
        encoding="utf-8",
    )
    rec = result["editing_blueprint"]["recommendation"]
    print(f"[ok] Artefatos Remotion gravados em: {dest_dir}")
    print(f"     - Composição sugerida: {rec['composition']} ({rec['aspect_ratio']})")
    print(f"     - Clipes gerados: {len(result['broll_timeline'])} | Palavras captions: {len(result['captions'])}")
    return 0


def _print_audit_report(report: Mapping[str, Any]) -> None:
    m = report["metrics"]
    print(
        f"[audit] Status={report['status']} | Perfil={report['profile']} | "
        f"{m['width']}x{m['height']} | {m['duration_s']}s | Shots={m['shots']} ({m['cuts_per_min']} cortes/min)"
    )
    if not report["issues"]:
        print("[audit] Nenhum problema encontrado.")
        return
    for issue in report["issues"]:
        print(f"  - [{issue['severity'].upper()}] {issue['code']}: {issue['message']}")


def _cmd_audit(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    if target.is_dir() or target.suffix.lower() == ".json":
        breakdown, out_dir, timeline_pack, _ = resolve_breakdown_and_dir(target)
        video_path = Path(str((breakdown.get("source") or {}).get("path") or ""))
    else:
        video_path = target
        out_dir = Path(args.out_dir).resolve() if args.out_dir else (REA_DIR / "out" / f"audit-{_slugify(target.stem)}")
        if args.fresh or not (out_dir / "breakdown.json").is_file():
            _run_rea_decompose(
                video_path,
                out_dir,
                lang="en",
                use_vlm=args.vlm,
                no_ocr=args.no_ocr,
                no_stems=True,
                with_asr=False,
            )
        breakdown, out_dir, timeline_pack, _ = resolve_breakdown_and_dir(out_dir)

    compare_data = None
    if args.ref and video_path.is_file():
        compare_dir = out_dir / "compare"
        cmd = resolve_rea_cli() + [
            "compare",
            str(Path(args.ref).resolve()),
            str(video_path),
            "-o",
            str(compare_dir),
        ]
        proc = subprocess.run(cmd, env=build_rea_env(enable_vlm_openrouter=False), check=False)
        if proc.returncode == 0 and (compare_dir / "compare.json").is_file():
            compare_data = json.loads((compare_dir / "compare.json").read_text(encoding="utf-8"))

    report = audit_breakdown(breakdown, timeline_pack, profile=args.profile, compare_data=compare_data)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "audit_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_audit_report(report)

    if args.strict and report["status"] == "FAIL":
        return 1
    return 0


def _cmd_beat_snap(args: argparse.Namespace) -> int:
    media = Path(args.media).resolve()
    audio_info = analyze_audio_beats(media)
    music = audio_info.get("music") or {}
    beats = [float(b) for b in (music.get("beats") or [])]

    summary: dict[str, Any] = {
        "media": str(media),
        "bpm": music.get("tempo_bpm"),
        "beat_strength": music.get("beat_strength"),
        "no_beat": bool(music.get("no_beat")),
        "key": music.get("key"),
        "beats_count": len(beats),
        "beats": beats,
    }

    if args.timeline:
        timeline_path = Path(args.timeline).resolve()
        raw = json.loads(timeline_path.read_text(encoding="utf-8"))
        snapped = snap_timeline_to_beats(
            raw,
            beats,
            fps=args.fps,
            tolerance_s=args.tolerance_s,
            min_clip_frames=args.min_clip_frames,
        )
        summary["snapped_cuts"] = snapped["snapped_cuts"]
        summary["total_frames"] = snapped["total_frames"]
        out_path = Path(args.out).resolve() if args.out else (timeline_path if args.write else None)
        if out_path is not None:
            out_path.write_text(
                json.dumps(snapped["timeline"], indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            summary["written_to"] = str(out_path)

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rea_bridge.py",
        description="Ponte rea-video <-> faceless-toolkit <-> remotion-studio.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_dec = sub.add_parser("decompose", help="Desmonta vídeo com rea-video herdando .env do monorepo")
    p_dec.add_argument("video", help="Caminho para o vídeo")
    p_dec.add_argument("-o", "--out", help="Diretório de saída (padrão: rea-video/out/<slug>)")
    p_dec.add_argument("--lang", choices=["en", "zh"], default="en")
    p_dec.add_argument("--vlm", action="store_true", help="Ativa análise visual VLM (usa OPENROUTER_API_KEY se REA_VLM_API_KEY estiver vazio)")
    p_dec.add_argument("--no-ocr", action="store_true")
    p_dec.add_argument("--no-packaging", action="store_true")
    p_dec.add_argument("--no-stems", action="store_true")
    p_dec.add_argument("--with-asr", action="store_true", help="Tenta ASR local caso rea-video[asr] esteja instalado")
    p_dec.add_argument("--ocr-lang", choices=["zh", "ja", "ko"])
    p_dec.add_argument("--workers", type=int, default=3)
    p_dec.set_defaults(func=_cmd_decompose)

    p_rem = sub.add_parser("to-remotion", help="Converte breakdown do rea-video em JSONs e blueprint do Remotion")
    p_rem.add_argument("target", help="Diretório out/ do rea-video ou arquivo breakdown.json")
    p_rem.add_argument("-o", "--out-dir", help="Diretório de saída dos JSONs/Markdown (padrão: <target>/remotion)")
    p_rem.add_argument("--apply-remotion", action="store_true", help="Grava diretamente em remotion-studio/src/")
    p_rem.add_argument("--style", default="auto", choices=["auto", "BearPixelCountdown", "NomadArchiveEssay", "FacelessShort"])
    p_rem.add_argument("--fps", type=int, default=30)
    p_rem.add_argument("--include-cta", action="store_true", help="Anexa overlay padrão de CTA no final")
    p_rem.add_argument("--export-assets", action="store_true", help="Copia stems para remotion-studio/public/reference/<slug>/")
    p_rem.add_argument("--slug", help="Identificador do projeto ao exportar assets")
    p_rem.set_defaults(func=_cmd_to_remotion)

    p_aud = sub.add_parser("audit", help="Audita pacing, áudio, batidas e Safe Zones 9:16 em um vídeo ou breakdown")
    p_aud.add_argument("target", help="Vídeo .mp4, diretório out/ ou breakdown.json")
    p_aud.add_argument("--profile", choices=["auto", "9:16", "16:9"], default="auto")
    p_aud.add_argument("-o", "--out-dir", help="Diretório para salvar decomposição/auditoria")
    p_aud.add_argument("--ref", help="Vídeo de referência para comparar camada visual via rea-video compare")
    p_aud.add_argument("--vlm", action="store_true")
    p_aud.add_argument("--no-ocr", action="store_true")
    p_aud.add_argument("--fresh", action="store_true", help="Força re-análise mesmo se breakdown.json existir")
    p_aud.add_argument("--strict", action="store_true", help="Retorna código 1 se houver erros (ex.: Safe Zone 9:16)")
    p_aud.add_argument("--json", action="store_true", help="Imprime relatório em JSON")
    p_aud.set_defaults(func=_cmd_audit)

    p_beat = sub.add_parser("beat-snap", help="Extrai BPM/batidas e alinha cortes do broll-timeline.json")
    p_beat.add_argument("media", help="Arquivo de áudio ou vídeo")
    p_beat.add_argument("--timeline", help="Caminho para broll-timeline.json")
    p_beat.add_argument("--fps", type=int, default=30)
    p_beat.add_argument("--tolerance-s", type=float, default=0.18, help="Janela máxima de ajuste em segundos")
    p_beat.add_argument("--min-clip-frames", type=int, default=12, help="Duração mínima preservada por clipe")
    p_beat.add_argument("--write", action="store_true", help="Sobrescreve --timeline no local")
    p_beat.add_argument("-o", "--out", help="Grava timeline ajustada em outro arquivo")
    p_beat.set_defaults(func=_cmd_beat_snap)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
