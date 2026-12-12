#!/usr/bin/env python3
"""Unified CLI for Meta platforms (Facebook Page, Instagram Business, and Threads) for Bear Pixel BR."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional
import urllib.error
import urllib.request

from meta_threads_scheduler import (
    install_cron,
    list_schedule,
    publish_due,
    publish_now,
    remove_cron,
)
from meta_publisher import (
    get_account_status,
    get_instagram_insights,
    get_thread_insights,
    list_facebook_comments,
    list_facebook_posts,
    list_instagram_comments,
    list_instagram_media,
    list_thread_replies,
    list_threads,
    load_meta_config,
    publish_facebook_post,
    publish_instagram_reel,
    publish_thread,
    refresh_threads_token,
    reply_facebook_comment,
    reply_instagram_comment,
    reply_thread,
)


def _print_output(data: object, as_json: bool = False) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                print("-" * 50)
                for k, v in item.items():
                    print(f"  {k}: {v}")
            else:
                print(item)
        return
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict):
                print(f"[{k}]")
                for sub_k, sub_v in v.items():
                    print(f"  {sub_k}: {sub_v}")
            else:
                print(f"{k}: {v}")
        return
    print(data)


def cmd_status(args: argparse.Namespace) -> None:
    status = get_account_status()
    if args.json:
        _print_output(status, as_json=True)
        return

    print("=== META PLATFORMS STATUS (Bear Pixel BR) ===")
    for platform in ("facebook", "instagram", "threads"):
        info = status.get(platform)
        if not info:
            print(f"[{platform.upper()}]: Não configurado")
            continue
        st = info.get("status")
        if st == "connected":
            print(f"[{platform.upper()}]: Conectado ✅")
            for k, v in info.items():
                if k != "status" and v is not None:
                    print(f"  - {k}: {v}")
        else:
            print(f"[{platform.upper()}]: Erro ❌ ({info.get('error')})")


def cmd_posts(args: argparse.Namespace) -> None:
    platform = args.platform.lower()
    limit = args.limit
    results: dict[str, Any] = {}

    if platform in ("facebook", "all"):
        try:
            results["facebook"] = list_facebook_posts(limit=limit)
        except Exception as exc:
            results["facebook"] = {"error": str(exc)}

    if platform in ("instagram", "all"):
        try:
            results["instagram"] = list_instagram_media(limit=limit)
        except Exception as exc:
            results["instagram"] = {"error": str(exc)}

    if platform in ("threads", "all"):
        try:
            results["threads"] = list_threads(limit=limit)
        except Exception as exc:
            results["threads"] = {"error": str(exc)}

    if args.json:
        _print_output(results, as_json=True)
        return

    for plat, items in results.items():
        print(f"\n=== POSTS: {plat.upper()} ===")
        if isinstance(items, dict) and "error" in items:
            print(f"Erro ao listar {plat}: {items['error']}")
            continue
        if not items:
            print(f"Nenhum post recente em {plat}.")
            continue
        for idx, item in enumerate(items, 1):
            pid = item.get("id")
            caption = (item.get("caption") or item.get("message") or item.get("text") or "").replace("\n", " ")
            cap_preview = caption[:80] + ("..." if len(caption) > 80 else "")
            likes = item.get("likes_count") or item.get("like_count") or 0
            comments = item.get("comments_count") or 0
            ts = item.get("timestamp") or item.get("created_time") or ""
            print(f"{idx}. [{pid}] {ts}")
            print(f"   Conteúdo: {cap_preview}")
            print(f"   Engajamento: {likes} curtidas | {comments} comentários")
            if item.get("permalink"):
                print(f"   Link: {item.get('permalink')}")


def cmd_comments_list(args: argparse.Namespace) -> None:
    platform = args.platform.lower()
    post_id = args.post_id
    limit = args.limit

    if platform == "facebook":
        if not post_id:
            posts = list_facebook_posts(limit=3)
            if not posts:
                print("Nenhum post encontrado no Facebook.")
                return
            post_id = posts[0]["id"]
            print(f"Post ID não especificado. Usando o post mais recente: {post_id}")
        comments = list_facebook_comments(post_id, limit=limit)

    elif platform == "instagram":
        if not post_id:
            media = list_instagram_media(limit=3)
            if not media:
                print("Nenhum post encontrado no Instagram.")
                return
            post_id = media[0]["id"]
            print(f"Post ID não especificado. Usando o post mais recente: {post_id}")
        comments = list_instagram_comments(post_id, limit=limit)

    elif platform == "threads":
        if not post_id:
            threads = list_threads(limit=3)
            if not threads:
                print("Nenhum thread encontrado.")
                return
            post_id = threads[0]["id"]
            print(f"Thread ID não especificado. Usando o thread mais recente: {post_id}")
        comments = list_thread_replies(post_id)

    else:
        print(f"Plataforma '{platform}' não suportada para listagem de comentários.")
        return

    if args.json:
        _print_output(comments, as_json=True)
        return

    print(f"\n=== COMENTÁRIOS ({platform.upper()} - Post: {post_id}) ===")
    if not comments:
        print("Nenhum comentário encontrado neste post.")
        return

    for c in comments:
        cid = c.get("id")
        user = c.get("username") or c.get("from", {}).get("name") or "Desconhecido"
        text = c.get("text") or c.get("message") or "[GIF / figurinha / sem texto]"
        ts = c.get("timestamp") or c.get("created_time") or ""
        likes = c.get("like_count", 0)
        print(f"\n💬 [{cid}] @{user} ({ts}) [Likes: {likes}]")
        print(f"   \"{text}\"")

        # Nested replies
        replies = c.get("replies", {}).get("data") or c.get("comments", {}).get("data") or []
        for r in replies:
            rid = r.get("id")
            r_user = r.get("username") or r.get("from", {}).get("name") or "Desconhecido"
            r_text = r.get("text") or r.get("message") or "[GIF / figurinha / sem texto]"
            print(f"   ↳ [{rid}] @{r_user}: \"{r_text}\"")


def cmd_comments_reply(args: argparse.Namespace) -> None:
    platform = args.platform.lower()
    cid = args.comment_id
    msg = args.message

    if not cid or not msg:
        print("Erro: --comment-id e --message são obrigatórios.")
        sys.exit(1)

    print(f"Enviando resposta para {platform.upper()} (ID: {cid})...")
    if platform == "facebook":
        res = reply_facebook_comment(cid, msg)
    elif platform == "instagram":
        res = reply_instagram_comment(cid, msg)
    elif platform == "threads":
        res = reply_thread(cid, msg)
    else:
        print(f"Plataforma '{platform}' não suportada para respostas.")
        sys.exit(1)

    print("Resposta publicada com sucesso! ✅")
    _print_output(res, as_json=args.json)


def cmd_insights(args: argparse.Namespace) -> None:
    platform = args.platform.lower()
    item_id = args.id

    if platform == "instagram":
        if not item_id:
            media = list_instagram_media(limit=1)
            if not media:
                print("Nenhum post recente no Instagram.")
                return
            item_id = media[0]["id"]
            print(f"ID não especificado. Analisando post mais recente: {item_id}")
        data = get_instagram_insights(item_id)
    elif platform == "threads":
        if not item_id:
            threads = list_threads(limit=1)
            if not threads:
                print("Nenhum thread recente.")
                return
            item_id = threads[0]["id"]
            print(f"ID não especificado. Analisando thread mais recente: {item_id}")
        data = get_thread_insights(item_id)
    else:
        print(f"Plataforma '{platform}' não suportada para insights pontuais.")
        return

    if args.json:
        _print_output(data, as_json=True)
        return

    print(f"\n=== INSIGHTS ({platform.upper()} - Item: {item_id}) ===")
    for metric in data:
        name = metric.get("name") or metric.get("title")
        vals = metric.get("values", [])
        total = metric.get("total_value", {}).get("value")
        val_str = str(total) if total is not None else str(vals)
        desc = metric.get("description", "")
        print(f"- {name}: {val_str} ({desc})")


def cmd_publish(args: argparse.Namespace) -> None:
    platform = args.platform.lower()
    caption = args.caption or ""
    video = args.video
    image = args.image
    schedule = args.schedule

    if platform == "facebook":
        sched_timestamp = None
        if schedule:
            try:
                dt = datetime.fromisoformat(schedule.replace("Z", "+00:00"))
                sched_timestamp = int(dt.timestamp())
            except Exception:
                try:
                    sched_timestamp = int(schedule)
                except Exception:
                    print("Formato de agendamento inválido. Use ISO 8601 (YYYY-MM-DDTHH:MM:SSZ) ou timestamp.")
                    sys.exit(1)
        res = publish_facebook_post(message=caption, scheduled_publish_time=sched_timestamp)
        print("Facebook post criado com sucesso! ✅")
        _print_output(res, as_json=args.json)

    elif platform == "instagram":
        if not video:
            print("Erro: Publicação no Instagram via API de Reels requer URL de vídeo (--video).")
            sys.exit(1)
        res = publish_instagram_reel(video_url=video, caption=caption)
        print("Instagram Reel publicado com sucesso! ✅")
        _print_output(res, as_json=args.json)

    elif platform == "threads":
        media_type = "TEXT"
        if video:
            media_type = "VIDEO"
        elif image:
            media_type = "IMAGE"
        res = publish_thread(text=caption, media_type=media_type, image_url=image, video_url=video)
        print("Thread publicado com sucesso! ✅")
        _print_output(res, as_json=args.json)

    else:
        print(f"Plataforma '{platform}' inválida.")
        sys.exit(1)


def cmd_refresh_token(args: argparse.Namespace) -> None:
    if args.platform.lower() == "threads":
        res = refresh_threads_token()
        print("Token do Threads renovado por mais 60 dias! ✅")
        _print_output(res, as_json=args.json)
    else:
        print(f"Renovação automática não necessária ou não suportada para {args.platform}.")


def build_parser() -> argparse.ArgumentParser:
    base_parser = argparse.ArgumentParser(add_help=False)
    base_parser.add_argument("--json", action="store_true", help="Retornar saída em formato JSON puro")

    parser = argparse.ArgumentParser(description="Meta CLI para Facebook, Instagram e Threads (Bear Pixel BR)", parents=[base_parser])
    subparsers = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = subparsers.add_parser("status", parents=[base_parser], help="Exibir contas conectadas e integridade dos tokens")
    p_status.set_defaults(func=cmd_status)

    # posts
    p_posts = subparsers.add_parser("posts", parents=[base_parser], help="Listar posts recentes")
    p_posts.add_argument("--platform", choices=["facebook", "instagram", "threads", "all"], default="all")
    p_posts.add_argument("--limit", type=int, default=5, help="Quantidade de posts a listar")
    p_posts.set_defaults(func=cmd_posts)

    # comments
    p_comments = subparsers.add_parser("comments", parents=[base_parser], help="Gerenciar e ler comentários")
    c_sub = p_comments.add_subparsers(dest="action", required=True)

    c_list = c_sub.add_parser("list", parents=[base_parser], help="Listar comentários de um post")
    c_list.add_argument("--platform", choices=["facebook", "instagram", "threads"], required=True)
    c_list.add_argument("--post-id", type=str, help="ID do post / mídia / thread")
    c_list.add_argument("--limit", type=int, default=20)
    c_list.set_defaults(func=cmd_comments_list)

    c_reply = c_sub.add_parser("reply", parents=[base_parser], help="Responder a um comentário")
    c_reply.add_argument("--platform", choices=["facebook", "instagram", "threads"], required=True)
    c_reply.add_argument("--comment-id", type=str, required=True, help="ID do comentário")
    c_reply.add_argument("--message", type=str, required=True, help="Texto da resposta")
    c_reply.set_defaults(func=cmd_comments_reply)

    # insights
    p_insights = subparsers.add_parser("insights", parents=[base_parser], help="Consultar estatísticas e métricas")
    p_insights.add_argument("--platform", choices=["instagram", "threads"], required=True)
    p_insights.add_argument("--id", type=str, help="ID do post ou thread")
    p_insights.set_defaults(func=cmd_insights)

    # publish
    p_publish = subparsers.add_parser("publish", parents=[base_parser], help="Publicar ou agendar posts")
    p_publish.add_argument("--platform", choices=["facebook", "instagram", "threads"], required=True)
    p_publish.add_argument("--caption", type=str, help="Legenda ou texto do post")
    p_publish.add_argument("--video", type=str, help="URL pública do vídeo")
    p_publish.add_argument("--image", type=str, help="URL pública da imagem")
    p_publish.add_argument("--schedule", type=str, help="Horário de agendamento (ISO ou timestamp)")
    p_publish.set_defaults(func=cmd_publish)

    # refresh-token
    p_ref = subparsers.add_parser("refresh-token", parents=[base_parser], help="Renovar tokens de acesso")
    p_ref.add_argument("--platform", choices=["threads"], default="threads")
    p_ref.set_defaults(func=cmd_refresh_token)

    # threads-schedule
    p_ts = subparsers.add_parser("threads-schedule", parents=[base_parser], help="Fila local de agendamento do Threads")
    p_ts.add_argument("action", choices=["list", "publish-due", "publish-now", "install-cron", "remove-cron"])
    p_ts.add_argument("--id", type=str, help="ID do corte (para publish-now)")
    p_ts.set_defaults(func=cmd_threads_schedule)

    # threads-remote & publica-remote (Publica Dashboard VPS)
    for sub_name, sub_help in [
        ("threads-remote", "Gerenciar fila remota no Publica Dashboard (compatível)"),
        ("publica-remote", "Gerenciar fila multi-rede no Publica Dashboard"),
    ]:
        p_tr = subparsers.add_parser(sub_name, parents=[base_parser], help=sub_help)
        p_tr.add_argument("action", choices=["status", "list", "push"])
        p_tr.add_argument("--file", type=Path, help="Caminho do JSON da fila para push em lote")
        p_tr.add_argument("--status-filter", dest="status_filter", default="all", help="Filtro de status para list")
        p_tr.add_argument(
            "--platform",
            choices=["all", "threads", "instagram", "facebook"],
            default="all",
            help="Filtro de plataforma para list",
        )
        p_tr.add_argument("--allow-import-published", action="store_true", help="Permite importar itens já publicados ao migrar")
        p_tr.add_argument("--overwrite-scheduled", action="store_true", help="Atualiza itens já agendados se existirem na VPS")
        p_tr.set_defaults(func=cmd_threads_remote)

    return parser


def cmd_threads_schedule(args: argparse.Namespace) -> None:
    if args.action == "list":
        list_schedule()
    elif args.action == "publish-due":
        publish_due()
    elif args.action == "publish-now":
        if not args.id:
            print("Erro: --id é obrigatório para publish-now.")
            sys.exit(1)
        publish_now(args.id)
    elif args.action == "install-cron":
        install_cron()
    elif args.action == "remove-cron":
        remove_cron()


def _load_publica_config() -> dict[str, str]:
    cfg_path = Path(__file__).resolve().parent / ".secrets" / "publica.json"
    cfg: dict[str, str] = {}
    if cfg_path.is_file():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    url = (os.environ.get("PUBLICA_URL") or cfg.get("url") or "").strip().rstrip("/")
    api_key = (os.environ.get("PUBLICA_API_KEY") or cfg.get("api_key") or "").strip()
    if not url or not api_key:
        raise RuntimeError(f"Credenciais ausentes em {cfg_path} (url e api_key).")
    return {"url": url, "api_key": api_key}


def _publica_request(path: str, method: str = "GET", payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    cfg = _load_publica_config()
    endpoint = f"{cfg['url']}{path}"
    data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        endpoint,
        data=data_bytes,
        headers={
            "X-API-Key": cfg["api_key"],
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "BearPixelCLI/1.0",
        },
        method=method.upper(),
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} em {endpoint}: {body}") from exc


def cmd_threads_remote(args: argparse.Namespace) -> None:
    if args.action == "status":
        res = _publica_request("/api/status")
        _print_output(res, as_json=args.json)
        return

    if args.action == "list":
        plat = getattr(args, "platform", "all") or "all"
        res = _publica_request(f"/api/posts?status={args.status_filter}&platform={plat}")
        if args.json:
            _print_output(res, as_json=True)
            return
        posts = res.get("posts", [])
        cnt = res.get("counts", {})
        print(
            f"=== PUBLICA VPS ({plat.upper()} | total={cnt.get('total', len(posts))} | "
            f"agendados={cnt.get('scheduled', 0)} | retry={cnt.get('retrying', 0)} | "
            f"publicados={cnt.get('published', 0)} | pausados={cnt.get('paused', 0)} | "
            f"falhas={cnt.get('failed', 0)}) ==="
        )
        for idx, p in enumerate(posts, 1):
            st = p.get("status")
            p_plat = str(p.get("platform") or "threads")
            when = p.get("published_at_brt") if st == "published" else (p.get("next_retry_at_brt") or p.get("due_at_brt"))
            print(f"{idx:02d}. [{p_plat:9s}] [{st:9s}] {p.get('cut_id'):15s} | {when or '--':20s} | {p.get('title')}")
        return

    if args.action == "push":
        default_file = Path(__file__).resolve().parent.parent / "remotion-studio" / "out" / "shorts" / "threads-schedule.json"
        target_file = args.file or default_file
        if not target_file.is_file():
            raise FileNotFoundError(f"Arquivo de fila não encontrado: {target_file}")
        raw = json.loads(target_file.read_text(encoding="utf-8"))
        items = raw.get("cuts") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            raise ValueError(f"Formato inválido em {target_file}")
        res = _publica_request(
            "/api/posts/batch",
            method="POST",
            payload={
                "items": items,
                "allow_import_published": bool(args.allow_import_published),
                "overwrite_scheduled": bool(args.overwrite_scheduled),
            },
        )
        _print_output(res, as_json=args.json)


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
