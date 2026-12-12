#!/usr/bin/env python3
"""Automated scheduler and publishing runner for Threads (@bearpixelbr)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
SCHEDULE_FILE = REPO_ROOT / "remotion-studio" / "out" / "shorts" / "threads-schedule.json"
CRON_COMMENT = "# BearPixelBR Threads Scheduler"

if str(TOOLKIT_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLKIT_DIR))

from meta_publisher import publish_thread, refresh_threads_token


def load_schedule() -> dict[str, Any]:
    if not SCHEDULE_FILE.exists():
        raise FileNotFoundError(f"Schedule file not found: {SCHEDULE_FILE}")
    with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_schedule(data: dict[str, Any]) -> None:
    SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def list_schedule() -> None:
    data = load_schedule()
    cuts = data.get("cuts", [])
    print(f"=== THREADS SCHEDULE ({data.get('account')}) ===")
    print(f"Total: {len(cuts)} | Publicados: {data.get('published_count', 0)} | Agendados: {data.get('scheduled_count', 0)}\n")

    for idx, c in enumerate(cuts, 1):
        st = c.get("status")
        icon = "✅" if st == "published" else "⏳"
        due = c.get("due_at_brt") or c.get("published_at")
        print(f"{idx:02d}. {icon} [{c['id']}] {c.get('title')} ({due})")
        if st == "published":
            print(f"    Post ID: {c.get('threads_post_id')} | {c.get('permalink')}")
        else:
            print(f"    Status: {st} | Video: {c.get('video_url')[:60]}...")


def publish_cut(cut: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    print(f"🚀 Publicando '{cut['id']}' no Threads...")
    res = publish_thread(
        text=cut["caption"],
        media_type="VIDEO",
        video_url=cut["video_url"],
    )
    post_id = res.get("id")
    cut["status"] = "published"
    cut["published_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cut["threads_post_id"] = post_id
    cut["permalink"] = f"https://www.threads.com/@bearpixelbr/post/{post_id}"

    data["published_count"] = sum(1 for c in data["cuts"] if c.get("status") == "published")
    data["scheduled_count"] = sum(1 for c in data["cuts"] if c.get("status") == "scheduled")
    save_schedule(data)
    print(f"✅ Publicado com sucesso! ID: {post_id}")
    return res


def publish_due() -> int:
    data = load_schedule()
    now_utc = datetime.now(timezone.utc)
    published_now = 0

    for cut in data.get("cuts", []):
        if cut.get("status") == "scheduled":
            due_str = cut.get("due_at_utc")
            if due_str:
                due_dt = datetime.fromisoformat(due_str.replace("Z", "+00:00"))
                if now_utc >= due_dt:
                    try:
                        publish_cut(cut, data)
                        published_now += 1
                        time.sleep(10)  # Brief delay between sequential posts if multiple are due
                    except Exception as exc:
                        print(f"❌ Erro ao publicar '{cut['id']}': {exc}")

    if published_now == 0:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Nenhum post pendente para o horário atual.")
    return published_now


def publish_now(cut_id: str) -> None:
    data = load_schedule()
    for cut in data.get("cuts", []):
        if cut.get("id") == cut_id:
            if cut.get("status") == "published":
                print(f"Aviso: O corte '{cut_id}' já consta como publicado.")
                return
            publish_cut(cut, data)
            return
    print(f"Erro: Corte '{cut_id}' não encontrado no agendamento.")
    sys.exit(1)


def install_cron() -> None:
    """Add a cron entry that runs publish_due every 30 minutes."""
    script_path = Path(__file__).resolve()
    python_bin = sys.executable
    cron_line = f"*/30 * * * * {python_bin} {script_path} --publish-due >> /tmp/threads_scheduler.log 2>&1 {CRON_COMMENT}"

    existing = ""
    try:
        res = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
        existing = res.stdout if res.returncode == 0 else ""
    except Exception:
        pass

    if CRON_COMMENT in existing:
        print("Cron job do Threads Scheduler já está instalado.")
        return

    new_crontab = (existing.strip() + "\n" + cron_line + "\n").lstrip("\n")
    proc = subprocess.run(["crontab", "-"], input=new_crontab, text=True, capture_output=True)
    if proc.returncode == 0:
        print("✅ Cron job instalado com sucesso! Verificando agendamentos a cada 30 minutos.")
    else:
        print(f"Erro ao instalar cron job: {proc.stderr}")


def remove_cron() -> None:
    """Remove cron entry."""
    try:
        res = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
        if res.returncode != 0:
            print("Nenhum crontab ativo.")
            return
        lines = [line for line in res.stdout.splitlines() if CRON_COMMENT not in line]
        new_crontab = "\n".join(lines) + ("\n" if lines else "")
        subprocess.run(["crontab", "-"], input=new_crontab, text=True, check=True)
        print("✅ Cron job removido.")
    except Exception as exc:
        print(f"Erro ao remover cron job: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Threads Automated Scheduler for Bear Pixel BR")
    parser.add_argument("--list", action="store_true", help="Listar todos os cortes agendados e status")
    parser.add_argument("--publish-due", action="store_true", help="Verificar e publicar cortes cujo horário já chegou")
    parser.add_argument("--publish-now", type=str, help="Publicar imediatamente um corte pelo ID")
    parser.add_argument("--install-cron", action="store_true", help="Instalar job no crontab do Linux")
    parser.add_argument("--remove-cron", action="store_true", help="Remover job do crontab do Linux")

    args = parser.parse_args()

    if args.list:
        list_schedule()
    elif args.publish_due:
        publish_due()
    elif args.publish_now:
        publish_now(args.publish_now)
    elif args.install_cron:
        install_cron()
    elif args.remove_cron:
        remove_cron()
    else:
        list_schedule()


if __name__ == "__main__":
    main()
