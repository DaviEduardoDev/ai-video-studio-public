#!/usr/bin/env python3
"""Unified CLI for YouTube publishing, analytics, reach/CTR reporting, and comments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from youtube_analytics import (
    default_date_range,
    ensure_reach_jobs,
    fetch_channel_overview,
    fetch_reach_summary,
    fetch_top_videos,
    fetch_video_breakdown,
    list_comments,
    reply_to_comment,
)
from youtube_auth import authenticate, build_services, get_token_path
from youtube_publisher import (
    add_to_playlist,
    delete_video,
    list_my_playlists,
    list_my_videos,
    set_thumbnail,
    update_video,
    upload_caption,
    upload_video,
)


def _print_output(data: object, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if isinstance(data, list):
        for item in data:
            print(item)
        return
    if isinstance(data, dict):
        for key, value in data.items():
            print(f"{key}: {value}")
        return
    print(data)


def _get_my_channel(youtube) -> dict:
    items = youtube.channels().list(part="id,snippet,statistics", mine=True).execute().get("items", [])
    if not items:
        raise RuntimeError("Nenhum canal do YouTube encontrado para a conta autenticada.")
    ch = items[0]
    stats = ch.get("statistics", {})
    return {
        "channel_id": ch["id"],
        "title": ch["snippet"]["title"],
        "custom_url": ch["snippet"].get("customUrl"),
        "subscribers": int(stats.get("subscriberCount", 0)),
        "views": int(stats.get("viewCount", 0)),
        "videos": int(stats.get("videoCount", 0)),
    }


def _cmd_auth(args: argparse.Namespace) -> None:
    authenticate(
        client_secret_path=args.client_secret,
        token_path=args.token_file,
        no_browser=args.no_browser,
        manual=args.manual,
        force_reauth=args.force,
    )
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    channel = _get_my_channel(svc.data)
    jobs = ensure_reach_jobs(svc.reporting) if args.setup_reach else []
    payload = {
        "authenticated": True,
        "token_saved_at": str(get_token_path(args.token_file)),
        "channel": channel,
        "reach_jobs": jobs,
    }
    _print_output(payload, args.json)


def _cmd_status(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    channel = _get_my_channel(svc.data)
    videos = list_my_videos(svc.data, max_results=args.limit)
    playlists = list_my_playlists(svc.data, max_results=20)
    jobs = svc.reporting.jobs().list().execute().get("jobs", [])
    payload = {
        "channel": channel,
        "recent_videos": videos,
        "playlists": playlists,
        "reporting_jobs": [
            {"id": j["id"], "report_type": j["reportTypeId"]} for j in jobs
        ],
    }
    _print_output(payload, args.json)


def _cmd_upload(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    description = args.description or ""
    if args.description_file:
        description = Path(args.description_file).read_text(encoding="utf-8")

    def _on_progress(fraction: float) -> None:
        if not args.json:
            print(f"Upload: {fraction * 100:.1f}%", end="\r", flush=True)

    result = upload_video(
        svc.data,
        video_path=args.video,
        title=args.title,
        description=description,
        tags=args.tags,
        category_id=args.category_id,
        language=args.language,
        privacy_status=args.privacy,
        publish_at=args.publish_at,
        made_for_kids=args.made_for_kids,
        contains_synthetic_media=args.synthetic_media,
        notify_subscribers=not args.no_notify,
        progress_cb=_on_progress,
    )
    if not args.json:
        print()

    vid = result["video_id"]
    if args.thumb:
        result["thumbnail"] = set_thumbnail(svc.data, vid, args.thumb)
    if args.srt:
        result["caption"] = upload_caption(svc.data, vid, args.srt, language=args.language)
    if args.playlist_id:
        result["playlist"] = add_to_playlist(svc.data, vid, args.playlist_id)

    _print_output(result, args.json)
    if result.get("private_locked_warning") and not args.json:
        print(
            "\nAVISO: O YouTube travou o vídeo em 'private' porque o projeto Google Cloud "
            "ainda não passou pela verificação/auditoria da API do YouTube. Publique no Studio "
            "ou conclua a verificação OAuth para uploads públicos diretos.",
            file=sys.stderr,
        )


def _cmd_update(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    description = args.description
    if args.description_file:
        description = Path(args.description_file).read_text(encoding="utf-8")

    out: dict = {}
    if any(x is not None for x in (args.title, description, args.tags, args.privacy, args.category_id, args.publish_at)):
        out["video"] = update_video(
            svc.data,
            args.video_id,
            title=args.title,
            description=description,
            tags=args.tags,
            privacy_status=args.privacy,
            category_id=args.category_id,
            publish_at=args.publish_at,
        )
    if args.thumb:
        out["thumbnail"] = set_thumbnail(svc.data, args.video_id, args.thumb)
    if args.srt:
        out["caption"] = upload_caption(svc.data, args.video_id, args.srt, language=args.language)
    if args.playlist_id:
        out["playlist"] = add_to_playlist(svc.data, args.video_id, args.playlist_id)

    _print_output(out, args.json)


def _cmd_analytics(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    start_date, end_date = default_date_range(args.days)
    if args.start_date:
        start_date = args.start_date
    if args.end_date:
        end_date = args.end_date

    if args.video_id:
        data = fetch_video_breakdown(svc.analytics, args.video_id, start_date, end_date)
    else:
        data = {
            "start_date": start_date,
            "end_date": end_date,
            "overview": fetch_channel_overview(svc.analytics, start_date, end_date),
            "top_videos": fetch_top_videos(svc.analytics, start_date, end_date, max_results=args.limit),
        }
    _print_output(data, args.json)


def _cmd_reach_setup(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    jobs = ensure_reach_jobs(svc.reporting)
    _print_output({"reach_jobs": jobs}, args.json)


def _cmd_reach(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    data = fetch_reach_summary(
        svc.reporting,
        svc.credentials,
        video_id=args.video_id,
        report_type=args.report_type,
        max_reports=args.max_reports,
    )
    _print_output(data, args.json)


def _cmd_comments(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    if args.comments_action == "list":
        channel_id = None if args.video_id else _get_my_channel(svc.data)["channel_id"]
        items = list_comments(
            svc.data,
            channel_id=channel_id,
            video_id=args.video_id,
            max_results=args.limit,
        )
        _print_output(items, args.json)
        return

    if args.comments_action == "reply":
        res = reply_to_comment(svc.data, args.comment_id, args.text)
        _print_output(res, args.json)


def _cmd_delete(args: argparse.Namespace) -> None:
    svc = build_services(client_secret_path=args.client_secret, token_path=args.token_file)
    res = delete_video(svc.data, args.video_id)
    _print_output(res, args.json)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automação YouTube (Data v3, Analytics v2, Reporting v1)")
    parser.add_argument("--client-secret", default=None, help="Caminho para client_secret_*.json")
    parser.add_argument("--token-file", default=None, help="Caminho para youtube_token.json")
    parser.add_argument("--json", action="store_true", default=False, help="Imprime saída em JSON")

    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--client-secret", default=argparse.SUPPRESS)
    shared.add_argument("--token-file", default=argparse.SUPPRESS)
    shared.add_argument("--json", action="store_true", default=argparse.SUPPRESS)

    sub = parser.add_subparsers(dest="command", required=True)

    p_auth = sub.add_parser("auth", parents=[shared], help="Autentica via OAuth2 e testa conexão com o canal")
    p_auth.add_argument("--no-browser", action="store_true", help="Não abre navegador automaticamente")
    p_auth.add_argument("--manual", action="store_true", help="Cola URL/código manualmente no terminal")
    p_auth.add_argument("--force", action="store_true", help="Força nova autenticação")
    p_auth.add_argument("--setup-reach", action="store_true", help="Já cria jobs de Reach na Reporting API")
    p_auth.set_defaults(func=_cmd_auth)

    p_status = sub.add_parser("status", parents=[shared], help="Mostra canal conectado, vídeos recentes, playlists e jobs")
    p_status.add_argument("--limit", type=int, default=10)
    p_status.set_defaults(func=_cmd_status)

    p_up = sub.add_parser("upload", parents=[shared], help="Envia vídeo + thumbnail + legenda .srt + playlist")
    p_up.add_argument("--video", required=True, help="Caminho do .mp4")
    p_up.add_argument("--title", required=True, help="Título do vídeo (máx 100 chars)")
    p_up.add_argument("--description", help="Descrição em texto")
    p_up.add_argument("--description-file", help="Arquivo .txt/.md com a descrição")
    p_up.add_argument("--tags", help="Tags separadas por vírgula")
    p_up.add_argument("--thumb", help="Thumbnail .png/.jpg")
    p_up.add_argument("--srt", help="Legenda .srt")
    p_up.add_argument("--playlist-id", help="ID da playlist")
    p_up.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    p_up.add_argument("--publish-at", help="ISO-8601 UTC (ex: 2026-11-20T21:00:00Z, requer privacy=private)")
    p_up.add_argument("--category-id", default="20", help="Categoria YouTube (20 = Gaming)")
    p_up.add_argument("--language", default="pt-BR")
    p_up.add_argument("--made-for-kids", action="store_true")
    p_up.add_argument("--synthetic-media", action="store_true")
    p_up.add_argument("--no-notify", action="store_true")
    p_up.set_defaults(func=_cmd_upload)

    p_upd = sub.add_parser("update", parents=[shared], help="Atualiza título/descrição/thumb/legenda de um vídeo existente")
    p_upd.add_argument("--video-id", required=True)
    p_upd.add_argument("--title")
    p_upd.add_argument("--description")
    p_upd.add_argument("--description-file")
    p_upd.add_argument("--tags")
    p_upd.add_argument("--thumb")
    p_upd.add_argument("--srt")
    p_upd.add_argument("--playlist-id")
    p_upd.add_argument("--privacy", choices=["private", "unlisted", "public"])
    p_upd.add_argument("--publish-at", help="ISO-8601 UTC (ex: 2026-11-25T20:00:00Z, requer privacy=private)")
    p_upd.add_argument("--category-id")
    p_upd.add_argument("--language", default="pt-BR")
    p_upd.set_defaults(func=_cmd_update)

    p_ana = sub.add_parser("analytics", parents=[shared], help="Consulta YouTube Analytics API v2")
    p_ana.add_argument("--video-id", help="Detalha um vídeo (métricas, origens de tráfego, retenção)")
    p_ana.add_argument("--days", type=int, default=28)
    p_ana.add_argument("--start-date", help="YYYY-MM-DD")
    p_ana.add_argument("--end-date", help="YYYY-MM-DD")
    p_ana.add_argument("--limit", type=int, default=15)
    p_ana.set_defaults(func=_cmd_analytics)

    p_rs = sub.add_parser("reach-setup", parents=[shared], help="Ativa jobs de Impressões e CTR na Reporting API")
    p_rs.set_defaults(func=_cmd_reach_setup)

    p_r = sub.add_parser("reach", parents=[shared], help="Lê impressões e CTR dos relatórios CSV da Reporting API")
    p_r.add_argument("--video-id", help="Filtra por um vídeo específico")
    p_r.add_argument("--report-type", default="channel_reach_basic_a1")
    p_r.add_argument("--max-reports", type=int, default=14)
    p_r.set_defaults(func=_cmd_reach)

    p_com = sub.add_parser("comments", parents=[shared], help="Lista ou responde comentários")
    com_sub = p_com.add_subparsers(dest="comments_action", required=True)
    p_cl = com_sub.add_parser("list", parents=[shared], help="Lista comentários recentes")
    p_cl.add_argument("--video-id", help="Filtra por vídeo")
    p_cl.add_argument("--limit", type=int, default=25)
    p_cl.set_defaults(func=_cmd_comments)

    p_cr = com_sub.add_parser("reply", parents=[shared], help="Responde a um comentário")
    p_cr.add_argument("--comment-id", required=True)
    p_cr.add_argument("--text", required=True)
    p_cr.set_defaults(func=_cmd_comments)

    p_del = sub.add_parser("delete", parents=[shared], help="Exclui permanentemente um vídeo do canal")
    p_del.add_argument("--video-id", required=True)
    p_del.set_defaults(func=_cmd_delete)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
