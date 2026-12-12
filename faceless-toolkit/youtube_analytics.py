"""YouTube Analytics API v2, Reporting API v1 (Reach/CTR), and Data API v3 comments."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from google.auth.transport.requests import AuthorizedSession

REACH_REPORT_TYPES: tuple[str, ...] = (
    "channel_reach_basic_a1",
    "channel_reach_combined_a1",
)


def default_date_range(days: int = 28) -> tuple[str, str]:
    """Return inclusive (start_date, end_date) ISO strings covering the last `days` days."""
    end = date.today()
    start = end - timedelta(days=max(1, days))
    return start.isoformat(), end.isoformat()


def _rows_to_dicts(response: dict[str, Any]) -> list[dict[str, Any]]:
    headers = [col["name"] for col in response.get("columnHeaders", [])]
    rows = response.get("rows", []) or []
    return [dict(zip(headers, row)) for row in rows]


def fetch_channel_overview(analytics: Any, start_date: str, end_date: str) -> dict[str, Any]:
    """Query channel-level summary metrics from the YouTube Analytics API v2."""
    res = (
        analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            metrics=(
                "views,estimatedMinutesWatched,averageViewDuration,"
                "subscribersGained,subscribersLost,likes,comments,shares"
            ),
        )
        .execute()
    )
    records = _rows_to_dicts(res)
    return records[0] if records else {}


def fetch_top_videos(
    analytics: Any,
    start_date: str,
    end_date: str,
    max_results: int = 20,
) -> list[dict[str, Any]]:
    """Query per-video performance metrics sorted by views."""
    res = (
        analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            dimensions="video",
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
            sort="-views",
            maxResults=max_results,
        )
        .execute()
    )
    return _rows_to_dicts(res)


def fetch_video_breakdown(
    analytics: Any,
    video_id: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Fetch summary, traffic sources, and retention curve for a single video."""
    summary_res = (
        analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            filters=f"video=={video_id}",
            metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage",
        )
        .execute()
    )
    traffic_res = (
        analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            filters=f"video=={video_id}",
            dimensions="insightTrafficSourceType",
            metrics="views,estimatedMinutesWatched",
            sort="-views",
        )
        .execute()
    )
    retention_res = (
        analytics.reports()
        .query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            filters=f"video=={video_id};audienceType==ORGANIC",
            dimensions="elapsedVideoTimeRatio",
            metrics="audienceWatchRatio,relativeRetentionPerformance",
        )
        .execute()
    )

    summary_rows = _rows_to_dicts(summary_res)
    return {
        "video_id": video_id,
        "start_date": start_date,
        "end_date": end_date,
        "summary": summary_rows[0] if summary_rows else {},
        "traffic_sources": _rows_to_dicts(traffic_res),
        "retention_curve": _rows_to_dicts(retention_res),
    }


def ensure_reach_jobs(
    reporting: Any,
    report_types: tuple[str, ...] = REACH_REPORT_TYPES,
) -> list[dict[str, Any]]:
    """Create missing YouTube Reporting API Reach jobs (needed for impressions and CTR)."""
    existing_jobs = reporting.jobs().list().execute().get("jobs", [])
    by_type = {job["reportTypeId"]: job for job in existing_jobs}

    results: list[dict[str, Any]] = []
    for report_type in report_types:
        if report_type in by_type:
            job = by_type[report_type]
            results.append({"report_type": report_type, "job_id": job["id"], "status": "existing"})
            continue
        created = (
            reporting.jobs()
            .create(body={"reportTypeId": report_type, "name": f"BearPixel {report_type}"})
            .execute()
        )
        results.append({"report_type": report_type, "job_id": created["id"], "status": "created"})
    return results


def parse_reach_csv(csv_text: str) -> list[dict[str, Any]]:
    """Parse raw YouTube Reporting API reach CSV text into typed row dicts."""
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, Any]] = []
    for row in reader:
        impressions = int(float(row.get("video_thumbnail_impressions") or 0))
        ctr = float(row.get("video_thumbnail_impressions_ctr") or 0.0)
        rows.append(
            {
                "date": (row.get("date") or "").strip(),
                "video_id": (row.get("video_id") or "").strip(),
                "impressions": impressions,
                "ctr": ctr,
            }
        )
    return rows


def aggregate_reach_rows(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate impressions and impression-weighted CTR across daily reach rows by video_id."""
    buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"impressions": 0, "estimated_clicks": 0.0, "dates": set()}
    )
    for row in rows:
        vid = row["video_id"]
        if not vid:
            continue
        impr = int(row["impressions"])
        ctr = float(row["ctr"])
        buckets[vid]["impressions"] += impr
        buckets[vid]["estimated_clicks"] += impr * ctr
        if row.get("date"):
            buckets[vid]["dates"].add(row["date"])

    summary: dict[str, dict[str, Any]] = {}
    for vid, data in buckets.items():
        impr = data["impressions"]
        clicks = data["estimated_clicks"]
        dates = sorted(data["dates"])
        summary[vid] = {
            "video_id": vid,
            "impressions": impr,
            "estimated_clicks": round(clicks, 2),
            "ctr": (clicks / impr) if impr > 0 else 0.0,
            "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
        }
    return summary


def deduplicate_reports(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only the newest report (latest createTime) for each reporting window."""
    latest_by_window: dict[tuple[str, str], dict[str, Any]] = {}
    for idx, rep in enumerate(reports):
        start_time = rep.get("startTime") or ""
        end_time = rep.get("endTime") or ""
        window_key = (
            (start_time, end_time)
            if (start_time or end_time)
            else ("__missing__", str(idx))
        )
        candidate_freshness = (rep.get("createTime") or "", rep.get("id") or "")
        existing = latest_by_window.get(window_key)
        if existing is None:
            latest_by_window[window_key] = rep
            continue
        existing_freshness = (existing.get("createTime") or "", existing.get("id") or "")
        if candidate_freshness > existing_freshness:
            latest_by_window[window_key] = rep

    return sorted(
        latest_by_window.values(),
        key=lambda r: (r.get("startTime") or "", r.get("createTime") or ""),
        reverse=True,
    )


def fetch_reach_summary(
    reporting: Any,
    credentials: Any,
    video_id: str | None = None,
    report_type: str = "channel_reach_basic_a1",
    max_reports: int = 14,
) -> dict[str, Any]:
    """Download available Reach CSV reports and aggregate impressions + CTR per video."""
    jobs = reporting.jobs().list().execute().get("jobs", [])
    job = next((j for j in jobs if j.get("reportTypeId") == report_type), None)
    if not job:
        return {
            "report_type": report_type,
            "job_id": None,
            "reports_found": 0,
            "videos": {},
            "note": "Job ainda não criado. Execute reach-setup primeiro.",
        }

    reports: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        list_kwargs: dict[str, Any] = {"jobId": job["id"]}
        if page_token:
            list_kwargs["pageToken"] = page_token
        page = reporting.jobs().reports().list(**list_kwargs).execute()
        reports.extend(page.get("reports", []) or [])
        next_token = page.get("nextPageToken")
        if not isinstance(next_token, str) or not next_token:
            break
        page_token = next_token

    if not reports:
        return {
            "report_type": report_type,
            "job_id": job["id"],
            "reports_found": 0,
            "videos": {},
            "note": "Relatórios diários são gerados pelo YouTube 24–48h após a criação do job.",
        }

    deduped_reports = deduplicate_reports(reports)
    selected_reports = deduped_reports[:max_reports]
    session = AuthorizedSession(credentials)
    all_rows: list[dict[str, Any]] = []
    for rep in selected_reports:
        resp = session.get(rep["downloadUrl"], timeout=60)
        resp.raise_for_status()
        all_rows.extend(parse_reach_csv(resp.text))

    aggregated = aggregate_reach_rows(all_rows)
    if video_id:
        aggregated = {video_id: aggregated[video_id]} if video_id in aggregated else {}

    return {
        "report_type": report_type,
        "job_id": job["id"],
        "reports_found": len(reports),
        "unique_reports": len(deduped_reports),
        "duplicates_skipped": len(reports) - len(deduped_reports),
        "reports_parsed": len(selected_reports),
        "videos": aggregated,
    }


def list_comments(
    youtube: Any,
    channel_id: str | None = None,
    video_id: str | None = None,
    max_results: int = 25,
) -> list[dict[str, Any]]:
    """List top-level comment threads for a video or across the entire channel."""
    params: dict[str, Any] = {
        "part": "snippet,replies",
        "maxResults": min(max_results, 100),
        "textFormat": "plainText",
        "order": "time",
    }
    if video_id:
        params["videoId"] = video_id
    elif channel_id:
        params["allThreadsRelatedToChannelId"] = channel_id
    else:
        raise ValueError("Informe video_id ou channel_id para listar comentários.")

    threads = youtube.commentThreads().list(**params).execute().get("items", [])
    parsed: list[dict[str, Any]] = []
    for thread in threads:
        top = thread["snippet"]["topLevelComment"]
        snip = top["snippet"]
        parsed.append(
            {
                "thread_id": thread["id"],
                "comment_id": top["id"],
                "video_id": snip.get("videoId"),
                "author": snip.get("authorDisplayName"),
                "text": snip.get("textDisplay"),
                "likes": int(snip.get("likeCount", 0)),
                "reply_count": int(thread["snippet"].get("totalReplyCount", 0)),
                "published_at": snip.get("publishedAt"),
            }
        )
    return parsed


def reply_to_comment(youtube: Any, parent_comment_id: str, text: str) -> dict[str, Any]:
    """Post a reply to an existing top-level YouTube comment."""
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("O texto da resposta não pode ser vazio.")

    res = (
        youtube.comments()
        .insert(
            part="snippet",
            body={"snippet": {"parentId": parent_comment_id, "textOriginal": clean_text}},
        )
        .execute()
    )
    return {
        "comment_id": res.get("id"),
        "parent_id": parent_comment_id,
        "text": res.get("snippet", {}).get("textOriginal", clean_text),
    }
