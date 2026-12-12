#!/usr/bin/env python3
"""Sync local monorepo credentials (.env and faceless-toolkit/.secrets) into integrations-api/ safely."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
SECRETS_DIR = REPO_ROOT / "faceless-toolkit" / ".secrets"
ROOT_ENV = REPO_ROOT / ".env"


def _parse_dotenv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepara integrations-api/.env e integrations-api/data/ a partir do monorepo.")
    parser.add_argument("--public-url", default="https://integrations.example.com", help="URL pública HTTPS da API")
    parser.add_argument("--read-only", action="store_true", help="Define READ_ONLY_MODE=true")
    parser.add_argument("--overwrite-env", action="store_true", help="Sobrescreve .env existente (gera nova API_KEY se não houver)")
    args = parser.parse_args()

    data_dir = HERE / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(data_dir, 0o700)

    # 1. Copy YouTube OAuth token + client_secret if present
    yt_token_src = SECRETS_DIR / "youtube_token.json"
    yt_token_dst = data_dir / "youtube_token.json"
    if yt_token_src.is_file():
        shutil.copy2(yt_token_src, yt_token_dst)
        os.chmod(yt_token_dst, 0o600)
        print(f"OK: copiado {yt_token_src.name} -> data/youtube_token.json")
    else:
        print(f"AVISO: {yt_token_src} não encontrado.")

    secret_matches = sorted(SECRETS_DIR.glob("client_secret*.json"))
    if secret_matches:
        cs_dst = data_dir / "client_secret.json"
        shutil.copy2(secret_matches[0], cs_dst)
        os.chmod(cs_dst, 0o600)
        print(f"OK: copiado {secret_matches[0].name} -> data/client_secret.json")

    # 2. Gather values from root .env and .secrets JSON files
    root_env = _parse_dotenv(ROOT_ENV)
    existing_env = _parse_dotenv(HERE / ".env")

    buffer_cfg: dict = {}
    if (SECRETS_DIR / "buffer.json").is_file():
        buffer_cfg = json.loads((SECRETS_DIR / "buffer.json").read_text(encoding="utf-8"))

    publica_cfg: dict = {}
    if (SECRETS_DIR / "publica.json").is_file():
        publica_cfg = json.loads((SECRETS_DIR / "publica.json").read_text(encoding="utf-8"))

    api_key = existing_env.get("API_KEY") or secrets.token_hex(32)
    env_path = HERE / ".env"
    if env_path.is_file() and not args.overwrite_env:
        print("OK: integrations-api/.env já existe (use --overwrite-env para regerar).")
        return 0

    lines = [
        "DATA_DIR=/data",
        f"PUBLIC_BASE_URL={args.public_url.rstrip('/')}",
        f"API_KEY={api_key}",
        f"READ_ONLY_MODE={'true' if args.read_only else 'false'}",
        "YOUTUBE_TOKEN_FILE=/data/youtube_token.json",
        "YOUTUBE_CLIENT_SECRET_FILE=/data/client_secret.json",
        f"BUFFER_ACCESS_TOKEN={buffer_cfg.get('access_token') or root_env.get('BUFFER_ACCESS_TOKEN', '')}",
        f"BUFFER_ORG_ID={buffer_cfg.get('organization_id') or root_env.get('BUFFER_ORG_ID', '')}",
        f"BUFFER_TIKTOK_CHANNEL_ID={((buffer_cfg.get('channels') or {}).get('tiktok') or {}).get('id') or root_env.get('BUFFER_TIKTOK_CHANNEL_ID', '')}",
        f"CLOUDINARY_CLOUD_NAME={root_env.get('CLOUDINARY_CLOUD_NAME', '')}",
        f"CLOUDINARY_UPLOAD_PRESET={root_env.get('CLOUDINARY_UPLOAD_PRESET', '')}",
        f"CLOUDINARY_API_KEY={root_env.get('CLOUDINARY_API_KEY', existing_env.get('CLOUDINARY_API_KEY', ''))}",
        f"CLOUDINARY_API_SECRET={root_env.get('CLOUDINARY_API_SECRET', existing_env.get('CLOUDINARY_API_SECRET', ''))}",
        f"PUBLICA_URL={publica_cfg.get('url', 'https://publica.example.com')}",
        f"PUBLICA_API_KEY={publica_cfg.get('api_key', '')}",
        f"OPENROUTER_API_KEY={root_env.get('OPENROUTER_API_KEY', '')}",
        f"OPENROUTER_MODEL={root_env.get('OPENROUTER_MODEL', 'anthropic/claude-sonnet-4.5')}",
        "TZ=America/Sao_Paulo",
    ]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(env_path, 0o600)
    print(f"OK: {env_path} gerado com permissão 0600 (API_KEY preservada/gerada sem exposição no terminal).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
