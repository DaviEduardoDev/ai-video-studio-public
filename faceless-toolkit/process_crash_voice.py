#!/usr/bin/env python3
"""
process_crash_voice.py — Edição & Masterização Broadcast da Locução
Canal: Bear Pixel BR | Episódio #03: Crash Bandicoot (PS1)

Modos de microfone (--mic):
  - am8 (padrão): Preset calibrado para microfone dinâmico cardióide Fifine AM8
      * highpass=f=80 + afftdn=nf=-30:tn=1 (ou arnndn apenas se --rnnoise for passado)
      * deesser suave (0.38)
      * EQ: corte de proximidade em 260 Hz (-2.2 dB), presença limpa em 4.8 kHz (+1.6 dB), ar sutil em 11 kHz (+1.0 dB)
      * compressor transparente (threshold -20 dB, ratio 2.3, makeup 3.0)
      * loudnorm EBU R128 (-14 LUFS, TP -1.0 dB, LRA 8)
      * preserva gravação contínua sem recortar retakes fixos da gravação antiga
  - m6 (legado): Preserva a cadeia e os cortes cirúrgicos da gravação original no lapela Fifine M6
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from faster_whisper import WhisperModel
from pydub import AudioSegment

TOOLKIT_DIR = Path(__file__).resolve().parent
REC_DIR = TOOLKIT_DIR / "recordings" / "crash_ps1"
RNNOISE_MODEL = TOOLKIT_DIR / "assets" / "arnndn" / "std.rnnn"
FFMPEG_BIN = str(TOOLKIT_DIR.parent / "manim-studio" / ".conda-env" / "bin" / "ffmpeg")

DEFAULT_INPUT_WAV = (
    REC_DIR / "narracao_bruta_longo.wav"
    if (REC_DIR / "narracao_bruta_longo.wav").exists()
    else REC_DIR / "narracao_bruta.wav"
)
EDITED_WAV = REC_DIR / "narracao_editada_raw.wav"
MASTERED_WAV = REC_DIR / "narracao_mastered.wav"
MASTERED_MP3 = REC_DIR / "narracao_mastered.mp3"
RAW_SEGMENTS_JSON = REC_DIR / "narracao_mastered.raw_segments.json"

COLD_OPEN_WAV = REC_DIR / 'regravacao_Cold Open (até "não vamos contar isso...").wav'
COLD_OPEN_SPAN_MS = (1200, 13900)

# Cortes cirúrgicos dos 7 retakes auditados na gravação AM8 `narracao_bruta_longo.wav` (em ms em silêncio < -65 dBFS)
AM8_V2_KEEP_SPANS_MS = [
    (380, 31310),     # Hook (fallback caso não exista COLD_OPEN_WAV)
    (43790, 253550),  # B1/B2 até "120 mil leituras." -> remove retake #2 (253.55..256.14)
    (256140, 344370), # "O silêncio..." até "totalmente previsível." -> remove retake #3 (344.37..348.83)
    (348830, 447950), # "Durante a produção..." até "na pele ou na calça." -> remove retake #4 "tremiam e torciam" (447.95..453.85)
    (453850, 464930), # "No lugar de imagens esticadas..." até "gradiente suave." -> remove retake #5 Gouraud (464.93..476.00)
    (476000, 521400), # "esse truque... sem sobrecarregar CPU." -> remove retake #6 (521.40..526.21)
    (526210, 577870), # "Agora só faltava..." até "chegavam do CD." -> remove retake #7 (577.87..600.40)
    (600400, 721850), # "Quando Crash... 1996, a distância..." até "...sem placa de vídeo 3D."
]


def build_filter_chain(mic: str, use_rnnoise: bool) -> str:
    """Constrói a cadeia de filtros FFmpeg adequada para Fifine AM8 ou M6 legado."""
    if mic == "m6":
        return (
            f"highpass=f=85,"
            f"arnndn=m={RNNOISE_MODEL},"
            f"deesser=i=0.75:m=0.5:f=0.5:s=o,"
            f"equalizer=f=320:t=q:w=1.8:g=-3.0,"
            f"equalizer=f=150:t=q:w=1.2:g=2.0,"
            f"equalizer=f=3400:t=q:w=1.1:g=2.8,"
            f"equalizer=f=10500:t=q:w=1.0:g=1.6,"
            f"acompressor=threshold=-24dB:ratio=2.8:attack=10:release=120:makeup=5.0,"
            f"agate=threshold=-46dB:ratio=2.5:attack=10:release=120,"
            f"loudnorm=I=-14:TP=-1.0:LRA=7"
        )

    denoise_stage = f"arnndn=m={RNNOISE_MODEL}" if use_rnnoise else "afftdn=nf=-52:tn=1"
    return (
        f"highpass=f=80,"
        f"{denoise_stage},"
        f"deesser=i=0.35:m=0.5:f=0.5:s=o,"
        f"equalizer=f=240:t=q:w=1.5:g=-1.8,"
        f"equalizer=f=135:t=q:w=1.2:g=1.0,"
        f"equalizer=f=4800:t=q:w=1.2:g=1.5,"
        f"equalizer=f=11000:t=q:w=1.0:g=0.8,"
        f"acompressor=threshold=-24dB:ratio=2.0:attack=15:release=140:makeup=1.4,"
        f"agate=threshold=-52dB:ratio=1.8:attack=12:release=180,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Processa e masteriza a locução do Episódio 03 (Crash Bandicoot PS1)."
    )
    parser.add_argument(
        "--mic",
        choices=["am8", "m6"],
        default="am8",
        help="Perfil de microfone: 'am8' (Fifine AM8 dinâmico, padrão) ou 'm6' (lapela legado).",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT_WAV,
        help="Arquivo de áudio bruto de entrada (padrão: recordings/crash_ps1/narracao_bruta_longo.wav).",
    )
    parser.add_argument(
        "--trim-start",
        type=float,
        default=0.0,
        help="Segundos a cortar no início no modo am8 sem lista fixa de retakes (padrão: 0.0).",
    )
    parser.add_argument(
        "--trim-end",
        type=float,
        default=None,
        help="Marca final em segundos no modo am8 sem lista fixa de retakes (opcional).",
    )
    parser.add_argument(
        "--apply-am8-cuts",
        action="store_true",
        help="Força os cortes cirúrgicos dos 6 retakes de AM8_V2_KEEP_SPANS_MS.",
    )
    parser.add_argument(
        "--rnnoise",
        action="store_true",
        help="Força uso de arnndn (RNNoise) em vez de afftdn=-52 no modo am8.",
    )
    parser.add_argument(
        "--force-shorts",
        action="store_true",
        help="Força re-masterização e re-transcrição dos 3 WAVs de abertura/fechamento dos Shorts.",
    )
    return parser.parse_args()


def transcribe_wav(model: WhisperModel, wav_path: Path, out_json: Path) -> list:
    aud = AudioSegment.from_file(str(wav_path))
    segments, _ = model.transcribe(
        str(wav_path),
        language="pt",
        word_timestamps=True,
        vad_filter=False,
    )
    raw_segs = []
    all_words = []
    for seg in segments:
        words = [
            {"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
            for w in (seg.words or [])
            if w.word.strip()
        ]
        all_words.extend(words)
        raw_segs.append({
            "id": seg.id,
            "start": round(seg.start, 3),
            "end": round(seg.end, 3),
            "text": seg.text.strip(),
            "words": words,
        })
    payload = {
        "duration": round(len(aud) / 1000.0, 3),
        "segments": raw_segs,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ Salvo: {out_json.name} ({len(raw_segs)} segs, {len(all_words)} palavras, {payload['duration']:.2f}s)")
    return raw_segs


def main() -> None:
    args = parse_args()
    input_wav: Path = args.input

    if not input_wav.exists():
        print(f"Erro: {input_wav} não encontrado.")
        sys.exit(1)
    if (args.mic == "m6" or args.rnnoise) and not RNNOISE_MODEL.exists():
        print(f"Erro: modelo RNNoise {RNNOISE_MODEL} não encontrado.")
        sys.exit(1)

    print(f"🎙️ [1/4] Carregando gravação bruta ({input_wav.name}) [perfil={args.mic.upper()}]...")
    audio = AudioSegment.from_file(str(input_wav))
    orig_sec = len(audio) / 1000.0
    print(f"   Original: {orig_sec:.2f}s | {audio.frame_rate} Hz | max={audio.max_dBFS:.1f} dBFS")

    fade_ms = 20
    if args.mic == "m6":
        part_a = audio[950:538600].fade_in(fade_ms).fade_out(fade_ms)
        part_b = audio[552250:702600].fade_in(fade_ms).fade_out(fade_ms)
        edited = part_a + part_b
        print(f"✂️ [2/4] Cortes legados M6 aplicados: {orig_sec:.2f}s -> {len(edited)/1000:.2f}s")
    elif args.apply_am8_cuts or input_wav.name == "narracao_bruta_longo.wav":
        edited = AudioSegment.empty()
        spans = list(AM8_V2_KEEP_SPANS_MS)
        if COLD_OPEN_WAV.exists():
            cold_raw = AudioSegment.from_file(str(COLD_OPEN_WAV))
            cs, ce = COLD_OPEN_SPAN_MS
            cold_piece = cold_raw[max(0, cs):min(len(cold_raw), ce)].fade_in(fade_ms).fade_out(fade_ms)
            edited += cold_piece
            print(f"   • Cold Open (regravado): {cs/1000:.2f}s..{ce/1000:.2f}s (+{len(cold_piece)/1000:.2f}s)")
            spans[0] = (10500, 31310)
        for idx, (s_ms, e_ms) in enumerate(spans, 1):
            piece = audio[max(0, s_ms):min(len(audio), e_ms)].fade_in(fade_ms).fade_out(fade_ms)
            edited += piece
            print(f"   • Bloco {idx}: {s_ms/1000:.2f}s..{e_ms/1000:.2f}s (+{len(piece)/1000:.2f}s)")
        print(f"✂️ [2/4] Cold Open + cortes AM8 aplicados: {orig_sec:.2f}s -> {len(edited)/1000:.2f}s")
    else:
        start_ms = max(0, int(round(args.trim_start * 1000)))
        end_ms = len(audio) if args.trim_end is None else min(len(audio), int(round(args.trim_end * 1000)))
        if end_ms <= start_ms:
            print(f"Erro: intervalo de corte inválido ({start_ms}ms .. {end_ms}ms).")
            sys.exit(1)
        edited = audio[start_ms:end_ms].fade_in(fade_ms).fade_out(fade_ms)
        print(f"✂️ [2/4] Trim AM8 ({start_ms/1000:.2f}s..{end_ms/1000:.2f}s): {orig_sec:.2f}s -> {len(edited)/1000:.2f}s")

    edited.export(str(EDITED_WAV), format="wav")

    studio_filter = build_filter_chain(args.mic, args.rnnoise)
    print(f"🎛️ [3/4] Aplicando preset {args.mic.upper()} + Loudnorm (-14 LUFS)...")
    ffmpeg_cmd = FFMPEG_BIN if Path(FFMPEG_BIN).exists() else "ffmpeg"
    subprocess.run(
        [
            ffmpeg_cmd, "-y", "-v", "error",
            "-i", str(EDITED_WAV),
            "-af", studio_filter,
            "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
            str(MASTERED_WAV),
        ],
        check=True,
    )

    m_aud = AudioSegment.from_file(str(MASTERED_WAV))
    print(f"   Masterizado longo: {len(m_aud)/1000:.2f}s | dBFS={m_aud.dBFS:.1f} | max={m_aud.max_dBFS:.1f} dBFS")

    channel_args = ["-af", "pan=stereo|c0=c0|c1=c0"] if m_aud.channels == 1 else ["-ac", "2"]
    subprocess.run(
        [
            ffmpeg_cmd, "-y", "-v", "error",
            "-i", str(MASTERED_WAV),
            *channel_args,
            "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100",
            str(MASTERED_MP3),
        ],
        check=True,
    )
    mp3_aud = AudioSegment.from_file(str(MASTERED_MP3))
    print(
        f"   MP3 masterizado ({MASTERED_MP3.name}): {len(mp3_aud)/1000:.2f}s | "
        f"ch={mp3_aud.channels} | dBFS={mp3_aud.dBFS:.1f} | max={mp3_aud.max_dBFS:.1f} dBFS"
    )

    # Masteriza também os 3 áudios de abertura/fechamento dos Shorts com a mesma cadeia AM8 (se necessário)
    short_master_jobs = []
    if args.mic == "am8":
        for idx in (1, 2, 3):
            raw_s = REC_DIR / f"abertura_fechamento_short_{idx}.wav"
            mast_s = REC_DIR / f"abertura_fechamento_short_{idx}_mastered.wav"
            json_s = REC_DIR / f"abertura_fechamento_short_{idx}_segments.json"
            up_to_date = (
                not args.force_shorts
                and mast_s.exists()
                and json_s.exists()
                and mast_s.stat().st_mtime >= raw_s.stat().st_mtime
                and json_s.stat().st_mtime >= raw_s.stat().st_mtime
            )
            if up_to_date:
                print(f"   ⏭️ Short {idx}: abertura/fechamento já masterizado e transcrito.")
                continue
            if raw_s.exists():
                subprocess.run(
                    [
                        ffmpeg_cmd, "-y", "-v", "error",
                        "-i", str(raw_s),
                        "-af", studio_filter,
                        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
                        str(mast_s),
                    ],
                    check=True,
                )
                sa = AudioSegment.from_file(str(mast_s))
                print(f"   Masterizado Short {idx}: {len(sa)/1000:.2f}s | dBFS={sa.dBFS:.1f} | max={sa.max_dBFS:.1f} dBFS")
                short_master_jobs.append((mast_s, json_s))

    print("📝 [4/4] Transcrevendo áudios masterizados com Faster-Whisper ('small')...")
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8)
    raw_segs = transcribe_wav(model, MASTERED_WAV, RAW_SEGMENTS_JSON)
    for mast_s, json_s in short_master_jobs:
        transcribe_wav(model, mast_s, json_s)

    if args.mic == "m6":
        print("\n=== CONFERÊNCIA DA EMENDA (~515s..550s) ===")
        for s in raw_segs:
            if 510.0 <= s["start"] <= 560.0:
                print(f"[{s['start']:6.2f} -> {s['end']:6.2f}] {s['text']}")


if __name__ == "__main__":
    main()
