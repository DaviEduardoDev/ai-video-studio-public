#!/usr/bin/env python3
"""
Gera efeitos sonoros (SFX) e trilha instrumental (BGM) em estéreo 44.1kHz
para enriquecer criativos no Remotion:
  - public/sfx/whoosh.mp3   (Transição rápida de câmera/celular)
  - public/sfx/pop.mp3      (Ping/Pop estilo notificação WhatsApp)
  - public/sfx/cash.mp3     (Chime/Ka-Ching de desconto/preço caindo)
  - public/sfx/sub_hit.mp3  (Impacto sub-grave cinematográfico no Hook e CTA)
  - public/sfx/bgm_loop.mp3 (Beat moderno Lo-Fi/Trap 120 BPM suave para fundo de locução)
"""
import math
import random
import struct
import subprocess
import wave
from pathlib import Path

SR = 44100


def save_wav(samples_lr, out_wav: Path):
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        buf = bytearray()
        for l_val, r_val in samples_lr:
            l_int = max(-32767, min(32767, int(l_val * 32767)))
            r_int = max(-32767, min(32767, int(r_val * 32767)))
            buf.extend(struct.pack("<hh", l_int, r_int))
        wf.writeframes(bytes(buf))
    print(f"[SFX] Gerado WAV: {out_wav}")


def make_rank_transition(out_wav: Path):
    """
    Transição/impacto retrô (0.5s):
    - Sub punch com sweep exponencial 95Hz -> 42Hz.
    - Acorde sintético retrô estilo brass/arcade (A3 + E4 + A4) com harmônicos ricos.
    - Ruído filtrado dinâmico estéreo simulando o impacto visual do bumper.
    """
    dur = 0.52
    n = int(SR * dur)
    samples = []
    random.seed(1337)
    lp_l, lp_r = 0.0, 0.0

    for i in range(n):
        t = i / SR
        u = i / n

        # 1. Sub-punch potente e limpo
        sub_freq = 95.0 * math.exp(-t * 16.0) + 40.0
        sub_phase = 2 * math.pi * sub_freq * t
        sub_env = math.exp(-t * 9.5) * min(1.0, t / 0.003)
        sub = math.sin(sub_phase) * sub_env * 0.55

        # 2. Acorde arcade / brass retrô sintetizado (A3 220Hz, E4 330Hz, A4 440Hz)
        brass_env = math.exp(-t * 6.5) * min(1.0, t / 0.008)
        # Ondas com harmônicos quentes
        s1 = math.sin(2 * math.pi * 220.0 * t) + 0.35 * math.sin(2 * math.pi * 440.0 * t)
        s2 = math.sin(2 * math.pi * 329.63 * t) + 0.25 * math.sin(2 * math.pi * 659.25 * t)
        s3 = math.sin(2 * math.pi * 440.0 * t) + 0.20 * math.sin(2 * math.pi * 880.0 * t)
        synth = (s1 * 0.4 + s2 * 0.35 + s3 * 0.3) * brass_env * 0.40

        # 3. Transiente de impacto / ruído filtrado curto
        noise_env = math.exp(-t * 28.0) * min(1.0, t / 0.002)
        cutoff = 0.08 + 0.35 * (1.0 - u)
        nl = (random.random() * 2 - 1)
        nr = (random.random() * 2 - 1)
        lp_l += cutoff * (nl - lp_l)
        lp_r += cutoff * (nr - lp_r)
        transient_l = lp_l * noise_env * 0.28
        transient_r = lp_r * noise_env * 0.28

        # Master limiter / saturação suave
        l_sig = math.tanh(sub + synth * 0.95 + transient_l) * 0.82
        r_sig = math.tanh(sub + synth * 1.05 + transient_r) * 0.82
        samples.append((l_sig, r_sig))

    save_wav(samples, out_wav)


def make_tech_hud_beep(out_wav: Path):
    """
    Bip digital sutil de telemetria / HUD de especificações técnicas (0.15s):
    - Chirp duplo digital limpo e cristalino (1760Hz -> 2400Hz).
    - Harmônico sutil e envelope curto sem estalo (anti-clipping).
    """
    dur = 0.15
    n = int(SR * dur)
    samples = []

    for i in range(n):
        t = i / SR
        if t < 0.045:
            f = 1760.0  # A6
            env = math.exp(-t * 45.0) * min(1.0, t / 0.002)
            sig = (math.sin(2 * math.pi * f * t) + 0.12 * math.sin(4 * math.pi * f * t)) * env * 0.45
        else:
            t2 = t - 0.045
            f = 2349.32  # D7
            env = math.exp(-t2 * 32.0) * min(1.0, t2 / 0.002)
            sig = (math.sin(2 * math.pi * f * t2) + 0.15 * math.sin(4 * math.pi * f * t2)) * env * 0.50
        samples.append((sig, sig))

    save_wav(samples, out_wav)


def make_image_pop(out_wav: Path):
    """
    Whoosh curto e suave (0.25s) com transiente sutil para entrada do DynamicImageFrame:
    - Vento sutil filtrado em sino suave.
    - Glide tonal quente (140Hz -> 280Hz) dando sensação de objeto físico entrando no enquadramento.
    """
    dur = 0.25
    n = int(SR * dur)
    samples = []
    random.seed(42)
    lp_l, lp_r = 0.0, 0.0
    phase = 0.0

    for i in range(n):
        t = i / SR
        u = i / n
        env = math.sin(math.pi * (u ** 0.65)) ** 2.0

        cutoff = 0.05 + 0.22 * math.sin(math.pi * u)
        nl = (random.random() * 2 - 1)
        nr = (random.random() * 2 - 1)
        lp_l += cutoff * (nl - lp_l)
        lp_r += cutoff * (nr - lp_r)

        freq = 140.0 + 160.0 * (u ** 0.8)
        phase += 2 * math.pi * freq / SR
        tone = math.sin(phase) * 0.25

        l_out = (lp_l * 0.4 + tone) * env * 0.45
        r_out = (lp_r * 0.4 + tone) * env * 0.45
        samples.append((l_out, r_out))

    save_wav(samples, out_wav)


def save_wav_and_mp3(samples_lr, out_mp3: Path):
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = out_mp3.with_suffix(".wav")
    with wave.open(str(tmp_wav), "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        buf = bytearray()
        for l_val, r_val in samples_lr:
            l_int = max(-32767, min(32767, int(l_val * 32767)))
            r_int = max(-32767, min(32767, int(r_val * 32767)))
            buf.extend(struct.pack("<hh", l_int, r_int))
        wf.writeframes(bytes(buf))

    ffmpeg = Path.home() / ".local/bin/ffmpeg"
    cmd = [
        str(ffmpeg if ffmpeg.exists() else "ffmpeg"),
        "-y",
        "-v",
        "error",
        "-i",
        str(tmp_wav),
        "-codec:a",
        "libmp3lame",
        "-b:a",
        "192k",
        str(out_mp3),
    ]
    subprocess.run(cmd, check=True)
    tmp_wav.unlink(missing_ok=True)
    print(f"[SFX] Gerado: {out_mp3}")


def make_whoosh(out_mp3: Path):
    dur = 0.38
    n = int(SR * dur)
    samples = []
    lp_l, lp_r = 0.0, 0.0
    phase = 0.0
    random.seed(42)
    for i in range(n):
        t = i / SR
        u = i / n
        # Envelope suave em sino assimétrico
        env = math.sin(math.pi * (u ** 0.75)) ** 1.8
        # Filtro passa-baixa varrendo de grave para agudo e voltando
        cutoff = 0.03 + 0.28 * math.sin(math.pi * u)
        nl = (random.random() * 2 - 1)
        nr = (random.random() * 2 - 1)
        lp_l += cutoff * (nl - lp_l)
        lp_r += cutoff * (nr - lp_r)
        # Tom sub-grave de movimento
        freq = 90 + 260 * math.sin(math.pi * u)
        phase += 2 * math.pi * freq / SR
        tone = math.sin(phase) * 0.35
        pan = u
        l_out = (lp_l * 0.7 + tone) * env * (1.0 - 0.3 * pan) * 0.75
        r_out = (lp_r * 0.7 + tone) * env * (0.7 + 0.3 * pan) * 0.75
        samples.append((l_out, r_out))
    save_wav_and_mp3(samples, out_mp3)


def make_pop(out_mp3: Path):
    # Ping duplo moderno estilo notificação de app (F5 -> C6)
    dur = 0.32
    n = int(SR * dur)
    samples = []
    for i in range(n):
        t = i / SR
        if t < 0.09:
            f = 698.46  # F5
            env = math.exp(-t * 28) * math.sin(min(1.0, t / 0.004) * math.pi / 2)
            sig = (math.sin(2 * math.pi * f * t) + 0.25 * math.sin(4 * math.pi * f * t)) * env
        else:
            t2 = t - 0.09
            f = 1046.50  # C6
            env = math.exp(-t2 * 18) * math.sin(min(1.0, t2 / 0.004) * math.pi / 2)
            sig = (math.sin(2 * math.pi * f * t2) + 0.3 * math.sin(4 * math.pi * f * t2)) * env
        samples.append((sig * 0.65, sig * 0.65))
    save_wav_and_mp3(samples, out_mp3)


def make_cash_chime(out_mp3: Path):
    # Som de "Desconto Desbloqueado / Ka-Ching" com harmônicos cristalinos
    dur = 0.65
    n = int(SR * dur)
    samples = []
    notes = [
        (0.00, 1318.5, 16.0, 0.45),  # E6
        (0.05, 1567.9, 14.0, 0.45),  # G6
        (0.10, 2093.0, 9.5, 0.65),   # C7
        (0.10, 4186.0, 15.0, 0.25),  # C8 brilho
    ]
    for i in range(n):
        t = i / SR
        val_l, val_r = 0.0, 0.0
        for start, freq, decay, amp in notes:
            if t >= start:
                dt = t - start
                env = math.exp(-dt * decay) * min(1.0, dt / 0.003)
                s = math.sin(2 * math.pi * freq * dt) + 0.2 * math.sin(2 * math.pi * (freq * 1.5) * dt)
                val_l += s * env * amp
                val_r += s * env * amp * 0.96
        samples.append((val_l * 0.65, val_r * 0.65))
    save_wav_and_mp3(samples, out_mp3)


def make_sub_hit(out_mp3: Path):
    # Impacto cinematográfico curto (Sub Drop + Punch)
    dur = 0.75
    n = int(SR * dur)
    samples = []
    phase = 0.0
    random.seed(7)
    for i in range(n):
        t = i / SR
        freq = 42.0 + 110.0 * math.exp(-t * 22.0)
        phase += 2 * math.pi * freq / SR
        env = math.exp(-t * 5.2) * min(1.0, t / 0.004)
        transient = (random.random() * 2 - 1) * math.exp(-t * 45.0) * 0.35
        sig = (math.tanh(math.sin(phase) * 1.5) * env + transient) * 0.8
        samples.append((sig, sig))
    save_wav_and_mp3(samples, out_mp3)


def make_bgm_loop(out_mp3: Path):
    # Trilha moderna Tech/Trap 120 BPM (40 segundos) desenhada para não embolar com a voz
    dur = 40.0
    n = int(SR * dur)
    bpm = 120.0
    beat_sec = 60.0 / bpm  # 0.5s por batida
    sixteenth = beat_sec / 4.0  # 0.125s

    # Progressão em Lá menor / Fá / Dó / Sol (frequências graves suaves)
    bass_prog = [55.0, 55.0, 43.65, 49.0]  # A1, A1, F1, G1 (muda a cada 2 segundos / 4 batidas)
    samples = []
    random.seed(99)
    bass_phase = 0.0

    for i in range(n):
        t = i / SR
        bar_idx = int(t / 2.0) % 4
        bar_t = t % 2.0
        beat_t = t % beat_sec
        six_idx = int(t / sixteenth) % 16
        six_t = t % sixteenth

        # 1. Kick suave nos tempos 0, 3 (sincopado), 8, 10
        kick = 0.0
        if six_idx in (0, 6, 8, 14):
            kf = 48.0 + 95.0 * math.exp(-six_t * 38.0)
            kenv = math.exp(-six_t * 16.0)
            kick = math.sin(2 * math.pi * kf * six_t) * kenv * 0.48

        # 2. Hi-hat fechado discreto (dá ritmo de anúncio dinâmico)
        hat = 0.0
        if six_idx % 2 == 0 or six_idx in (7, 15):
            h_decay = 65.0 if six_idx % 2 == 0 else 95.0
            henv = math.exp(-six_t * h_decay)
            noise = (random.random() * 2 - 1)
            hat = noise * henv * (0.14 if six_idx % 4 == 0 else 0.08)

        # 3. Clap/Rimshot suave nos tempos 4 e 12 (batida 2 e 4)
        rim = 0.0
        if six_idx in (4, 12):
            renv = math.exp(-six_t * 32.0)
            rim = (math.sin(2 * math.pi * 380 * six_t) * 0.4 + (random.random() * 2 - 1) * 0.6) * renv * 0.22

        # 4. Sub-bass quente com sidechain no kick
        bf = bass_prog[bar_idx]
        bass_phase += 2 * math.pi * bf / SR
        sidechain = min(1.0, beat_t / 0.12)
        bass = (math.sin(bass_phase) + 0.25 * math.sin(bass_phase * 2)) * 0.26 * sidechain

        # 5. Pad atmosférico estéreo (filtragem suave abaixo da faixa vocal)
        pad_l = math.sin(2 * math.pi * (bf * 4) * t) * 0.05 + math.sin(2 * math.pi * (bf * 6) * t) * 0.035
        pad_r = math.sin(2 * math.pi * (bf * 4 * 1.002) * t) * 0.05 + math.sin(2 * math.pi * (bf * 6 * 0.998) * t) * 0.035

        # Fade-in e Fade-out suaves
        master_env = min(1.0, t / 0.8, (dur - t) / 1.2)
        l_ch = (kick + bass + rim + hat * 0.85 + pad_l) * master_env
        r_ch = (kick + bass + rim + hat * 1.15 + pad_r) * master_env
        samples.append((l_ch, r_ch))

    save_wav_and_mp3(samples, out_mp3)


def make_intro_materialize(out_wav: Path):
    """
    Teletransporte / Materialização pixel a pixel 16-bit (0.78s, ~frames 0-23):
    - Varredura arpejada estilo chiptune SNES/Mega Man (E4 -> B4 -> E5 -> G#5 -> B5).
    - Pulso final nítido de encaixe do mascote em ~0.68s.
    """
    dur = 0.78
    n = int(SR * dur)
    samples = []
    notes = [329.63, 493.88, 659.25, 830.61, 987.77, 1318.51]
    step_sec = 0.11

    for i in range(n):
        t = i / SR
        master_env = min(1.0, t / 0.012) * max(0.0, min(1.0, (dur - t) / 0.08))
        note_idx = min(len(notes) - 1, int(t / step_sec))
        freq = notes[note_idx]
        # Onda quadrada suave (harmônicos ímpares limitados para soar 16-bit sem estridência)
        sq = (
            math.sin(2 * math.pi * freq * t)
            + 0.28 * math.sin(2 * math.pi * (freq * 3.0) * t)
            + 0.10 * math.sin(2 * math.pi * (freq * 5.0) * t)
        )
        local_t = t % step_sec
        step_env = 0.45 + 0.55 * math.exp(-local_t * 14.0)

        # Snap metálico curto no encaixe (~0.66s)
        snap = 0.0
        if t >= 0.66:
            dt = t - 0.66
            snap = math.sin(2 * math.pi * 1975.53 * dt) * math.exp(-dt * 24.0) * 0.45

        sig = (sq * 0.22 * step_env + snap) * master_env * 0.68
        samples.append((sig * 0.96, sig * 1.0))

    save_wav(samples, out_wav)


def make_intro_powerup(out_wav: Path):
    """
    Acorde de logo 16-bit retrô estilo console clássico (0.85s, ~frames 22-48):
    - Dó# / Fá# / Lás / Mi brilho nostálgico estilo SNES logo chime.
    """
    dur = 0.85
    n = int(SR * dur)
    samples = []
    chord = [
        (0.00, 523.25, 5.2, 0.36),   # C5
        (0.04, 659.25, 4.8, 0.36),   # E5
        (0.08, 783.99, 4.4, 0.36),   # G5
        (0.12, 1046.50, 3.6, 0.42),  # C6
    ]
    for i in range(n):
        t = i / SR
        vl, vr = 0.0, 0.0
        for start, freq, decay, amp in chord:
            if t >= start:
                dt = t - start
                env = math.exp(-dt * decay) * min(1.0, dt / 0.006)
                wave_s = (
                    math.sin(2 * math.pi * freq * dt)
                    + 0.22 * math.sin(4 * math.pi * freq * dt)
                )
                vl += wave_s * env * amp
                vr += wave_s * env * amp * 0.94
        samples.append((math.tanh(vl * 0.7) * 0.72, math.tanh(vr * 0.7) * 0.72))

    save_wav(samples, out_wav)


def main():
    sfx_dir = Path(__file__).resolve().parent.parent / "remotion-studio/public/sfx"
    sfx_dir.mkdir(parents=True, exist_ok=True)

    # 1. Efeitos de Retro Gaming & Documentary (Novos)
    make_rank_transition(sfx_dir / "rank_transition.wav")
    make_tech_hud_beep(sfx_dir / "tech_hud_beep.wav")
    make_image_pop(sfx_dir / "image_pop.wav")
    make_intro_materialize(sfx_dir / "intro_materialize.wav")
    make_intro_powerup(sfx_dir / "intro_powerup.wav")

    # 2. Efeitos legados para outras composições
    make_whoosh(sfx_dir / "whoosh.mp3")
    make_pop(sfx_dir / "pop.mp3")
    make_cash_chime(sfx_dir / "cash.mp3")
    make_sub_hit(sfx_dir / "sub_hit.mp3")
    if not (sfx_dir / "bgm_loop.mp3").exists():
        make_bgm_loop(sfx_dir / "bgm_loop.mp3")


if __name__ == "__main__":
    main()
