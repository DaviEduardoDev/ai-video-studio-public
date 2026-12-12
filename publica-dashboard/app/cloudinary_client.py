"""Cloudinary URL parser and signed Admin/Upload Destroy API helper."""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any
from urllib.parse import unquote, urlparse
import httpx

TRANSFORM_SEG_RE = re.compile(r"^(?:[a-z]{1,4}_[^/]+|[^/]*,[^/]*)$")
VERSION_SEG_RE = re.compile(r"^v\d+$")


def parse_cloudinary_url(url: str, cloud_name: str) -> dict[str, str] | None:
    """Extract (resource_type, public_id) from a Cloudinary delivery URL for the configured cloud."""
    if not url or not cloud_name:
        return None
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() != "res.cloudinary.com":
        return None

    parts = [unquote(seg) for seg in parsed.path.split("/") if seg]
    if len(parts) < 4 or parts[0] != cloud_name:
        return None

    resource_type = parts[1]
    delivery_type = parts[2]
    if resource_type not in {"video", "image", "raw"} or delivery_type != "upload":
        return None

    tail = parts[3:]
    # Prefer segments strictly after version token v123456
    version_idx = None
    for idx, seg in enumerate(tail):
        if VERSION_SEG_RE.match(seg):
            version_idx = idx
            break

    if version_idx is not None:
        asset_parts = tail[version_idx + 1 :]
    else:
        asset_parts = list(tail)
        while len(asset_parts) > 1 and TRANSFORM_SEG_RE.match(asset_parts[0]):
            asset_parts.pop(0)

    if not asset_parts:
        return None

    joined = "/".join(asset_parts)
    if "." in asset_parts[-1]:
        joined = joined.rsplit(".", 1)[0]
    if not joined:
        return None

    return {"resource_type": resource_type, "public_id": joined}


def destroy_cloudinary_asset(
    *,
    cloud_name: str,
    api_key: str,
    api_secret: str,
    public_id: str,
    resource_type: str = "video",
) -> dict[str, Any]:
    """Delete an uploaded Cloudinary asset via signed Upload Destroy API."""
    if not (cloud_name and api_key and api_secret):
        raise RuntimeError("CLOUDINARY_API_KEY e CLOUDINARY_API_SECRET não configurados para limpeza.")

    timestamp = int(time.time())
    signature_raw = f"public_id={public_id}&timestamp={timestamp}{api_secret}"
    signature = hashlib.sha1(signature_raw.encode("utf-8")).hexdigest()

    endpoint = f"https://api.cloudinary.com/v1_1/{cloud_name}/{resource_type}/destroy"
    data = {
        "public_id": public_id,
        "timestamp": str(timestamp),
        "api_key": api_key,
        "signature": signature,
        "invalidate": "true",
    }

    with httpx.Client(timeout=25.0) as client:
        resp = client.post(endpoint, data=data)

    if resp.status_code >= 400:
        raise RuntimeError(f"Cloudinary HTTP {resp.status_code}: {resp.text[:300]}")

    body = resp.json() if resp.content else {}
    return {
        "result": body.get("result", "unknown"),
        "public_id": public_id,
        "resource_type": resource_type,
    }
