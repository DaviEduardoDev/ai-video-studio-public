#!/usr/bin/env python3
"""
Executa o Claude Sonnet 4.5 como Diretor Audiovisual Sênior do Bear Pixel BR.
Gera a timeline refinada sem repetições excessivas, priorizando gameplay e sincronia com a narração.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file(REPO_ROOT / ".env")
_load_env_file(Path(__file__).resolve().parent / ".env")

OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
MODEL = os.environ.get("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5").strip()

PROMPT = """Você é o Diretor Audiovisual Sênior do canal Bear Pixel BR (estilo Digital Foundry Retro / Ahoy).
Sua missão é criar o roteiro de cortes cinematográficos da timeline de B-Roll (JSON) para o documentário:
"COMO ENFIARAM JOGOS 3D NUM PORTÁTIL SEM PLACA 3D?"
Duração exata total da timeline: 19443 frames @ 30fps (648.1 segundos).

SEÇÕES NARRATIVAS E SINCRONIA:
1. [0 a 1196 frames]: INTRODUÇÃO
   - 0 a 220: Narrador fala da evolução do Super Nintendo para 2D -> DEVE USAR "broll/00_snes_console_hardware.jpg"
   - 220 a 450: Narrador fala da falta de chip 3D no GBA -> DEVE USAR "broll/01_gba_arm7tdmi_chip.jpg"
   - 450 a 720: Jogos pareciam ter saído do PlayStation -> "broll/03b_ps1_original_console.jpg" seguido de gameplay rápido de impacto "broll/04_tony_hawk_2_gameplay.mp4"
   - 720 a 1196: Lançamento do GBA em 2001 -> "broll/02_gba_console_hardware.jpg" + "broll/06_tony_hawk_warehouse_gameplay.mp4"

2. [1196 a 4102 frames]: O GARGALO NO HARDWARE: A FALTA DE GPU 3D
   - No primeiro shot (frame 1196): chapter_title: "O GARGALO NO HARDWARE: A FALTA DE GPU 3D"
   - Comparação arquitetural: "broll/03_ps1_gte_chip.jpg" (GTE Coprocessor), "broll/03_ridge_racer_boxart.jpg", "broll/01_gba_arm7tdmi_chip.jpg", "broll/02_gba_console_hardware.jpg", alternados com gameplay longo "broll/07_driver_2_chicago_gameplay.mp4" demonstrando software rendering.

3. [4102 a 6795 frames]: TOP #05 - TONY HAWK'S PRO SKATER 2
   - No primeiro shot (frame 4102): rank_number: 5, game_title: "TONY HAWK'S PRO SKATER 2"
   - Dê prioridade MÁXIMA ao GAMEPLAY longo e imersivo (9s a 15s = 270 a 450 frames): "broll/04_tony_hawk_2_gameplay.mp4" e "broll/06_tony_hawk_warehouse_gameplay.mp4".
   - A capa oficial "broll/05_tony_hawk_2_boxart.jpg" DEVE APARECER APENAS UMA VEZ (4s = 120 frames).
   - NUNCA repita a imagem do chip ARM7 dentro desta seção. Deixe o gameplay brilhar!

4. [6795 a 9357 frames]: TOP #04 - DRIVER 2 ADVANCE
   - No primeiro shot (frame 6795): rank_number: 4, game_title: "DRIVER 2 ADVANCE"
   - Gameplay longo em Chicago e Havana: "broll/07_driver_2_chicago_gameplay.mp4" e "broll/09_driver_2_havana_gameplay.mp4" (9s a 15s por tomada).
   - A imagem "broll/08_driver_2_cartridge.jpg" DEVE APARECER APENAS UMA VEZ (4s = 120 frames).

5. [9357 a 11817 frames]: TOP #03 - V-RALLY 3
   - No primeiro shot (frame 9357): rank_number: 3, game_title: "V-RALLY 3"
   - Gameplay longo na terra e no cockpit: "broll/10_v_rally_3_dirt_gameplay.mp4" e "broll/12_v_rally_3_cockpit_gameplay.mp4" (9s a 15s por tomada).
   - A imagem "broll/11_v_rally_3_boxart.jpg" DEVE APARECER APENAS UMA VEZ (4s = 120 frames).

6. [11817 a 14218 frames]: TOP #02 - ASTERIX & OBELIX XXL
   - No primeiro shot (frame 11817): rank_number: 2, game_title: "ASTERIX & OBELIX XXL"
   - Gameplay longo de combate e vila: "broll/13_asterix_xxl_combat_gameplay.mp4" e "broll/15_asterix_xxl_village_gameplay.mp4" (9s a 15s por tomada).
   - A imagem "broll/14_asterix_xxl_boxart.jpg" DEVE APARECER APENAS UMA VEZ (4s = 120 frames).

7. [14218 a 17214 frames]: TOP #01 - WING COMMANDER PROPHECY
   - No primeiro shot (frame 14218): rank_number: 1, game_title: "WING COMMANDER PROPHECY"
   - Gameplay longo de combate espacial e naves capitais: "broll/16_wing_commander_combat_gameplay.mp4" (pode durar até 20s/600f!) e "broll/18_wing_commander_capital_ship.mp4".
   - A imagem "broll/17_wing_commander_boxart.jpg" DEVE APARECER APENAS UMA VEZ (4s = 120 frames).

8. [17214 a 19443 frames]: O LEGADO DO SILÍCIO: CRIATIVIDADE NO LIMITE
   - No primeiro shot (frame 17214): chapter_title: "O LEGADO DO SILÍCIO: CRIATIVIDADE NO LIMITE"
   - "broll/19_gba_console_sp_hardware.jpg" (uma vez, 5s), seguido dos melhores momentos de gameplay em ação dos 5 jogos (Wing Commander, V-Rally, Driver 2, Asterix, Tony Hawk) celebrando a era de ouro da engenharia de software portátil.

DIRETRIZES DE DIREÇÃO CINEMATOGRÁFICA:
1. Tomadas de Gameplay: 8 a 15 segundos (240 a 450 frames). Deixe a física, as curvas e a ação fluírem!
2. Tomadas de Imagens: 3.5 a 5 segundos (105 a 150 frames). Use APENAS UMA VEZ para cada capa ou hardware específico. NÃO repita a mesma imagem repetidamente!
3. Continuidade estrita: startFrame[0] = 0, startFrame[i] = startFrame[i-1] + durationInFrames[i-1], e o último frame deve terminar exatamente em 19443.
4. Efeitos de câmera ("motion"): "zoom-in", "zoom-out", "pan-right", "pan-left".

Retorne ESTRITAMENTE um JSON Array válido, sem introdução, sem explicações em texto.
Schema do JSON:
[
  {
    "src": "broll/<arquivo>",
    "type": "video" | "image",
    "startFrame": 0,
    "durationInFrames": 220,
    "motion": "zoom-in",
    "caption_label": "Super Nintendo Entertainment System (1990)",
    "tech_card": "PROCESSADOR RICOH 5A22 • 16-BIT 2D",
    "rank_number": null,
    "game_title": null,
    "chapter_title": null
  }
]
"""

def main():
    if not OPENROUTER_KEY or OPENROUTER_KEY == "COLE_SUA_CHAVE_AQUI":
        print("❌ Defina OPENROUTER_API_KEY no arquivo .env na raiz do projeto antes de executar.", file=sys.stderr)
        sys.exit(1)
    print(f"🎬 [Claude Director] Conectando ao {MODEL} via OpenRouter...")
    req_body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0.1,
        "max_tokens": 8192,
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/ai-video-studio",
        "X-Title": "Bear Pixel BR - Visual Director",
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(req_body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        raw = res["choices"][0]["message"]["content"].strip()
        if "```json" in raw:
            raw = raw.split("```json", 1)[1].split("```", 1)[0].strip()
        elif "```" in raw:
            raw = raw.split("```", 1)[1].split("```", 1)[0].strip()

        timeline = json.loads(raw)
        print(f"✨ [Claude Director] Sucesso! Claude gerou {len(timeline)} cenas de alta direção.")
        
        out_file = REPO_ROOT / "remotion-studio/src/claude_raw_timeline.json"
        out_file.write_text(json.dumps(timeline, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"📁 Salvo em: {out_file}")

if __name__ == "__main__":
    main()
