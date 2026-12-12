"""OAuth2 authentication and service builders for YouTube Data, Analytics, and Reporting APIs."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urlparse

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import Resource, build

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLKIT_DIR = Path(__file__).resolve().parent
DEFAULT_SECRETS_DIR = TOOLKIT_DIR / ".secrets"
DEFAULT_TOKEN_PATH = DEFAULT_SECRETS_DIR / "youtube_token.json"

YOUTUBE_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)


@dataclass(frozen=True)
class YouTubeServices:
    """Container holding authenticated Google API discovery clients."""

    data: Resource
    analytics: Resource
    reporting: Resource
    credentials: Credentials


def load_dotenv_defaults(env_path: Path | None = None) -> None:
    """Populate os.environ with unset key=value entries from the repository .env file."""
    target = env_path or (REPO_ROOT / ".env")
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def find_client_secret_file(
    explicit_path: str | Path | None = None,
    repo_root: Path | None = None,
) -> Path:
    """Locate the Google OAuth desktop client_secret JSON without hardcoding credentials."""
    if explicit_path:
        candidate = Path(explicit_path).expanduser().resolve()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Arquivo OAuth não encontrado em: {candidate}")

    env_path = os.environ.get("YOUTUBE_CLIENT_SECRET_FILE", "").strip()
    if env_path:
        candidate = Path(env_path).expanduser()
        if not candidate.is_absolute():
            candidate = (repo_root or REPO_ROOT) / candidate
        if candidate.is_file():
            return candidate.resolve()
        raise FileNotFoundError(f"YOUTUBE_CLIENT_SECRET_FILE inválido: {candidate}")

    root = repo_root or REPO_ROOT
    search_dirs = (
        root / "faceless-toolkit" / ".secrets",
        root,
    )
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        matches = sorted(directory.glob("client_secret*.json"))
        if matches:
            return matches[0].resolve()

    raise FileNotFoundError(
        "Nenhum arquivo client_secret*.json encontrado em faceless-toolkit/.secrets/ nem na raiz do repositório."
    )


def get_token_path(
    explicit_path: str | Path | None = None,
    repo_root: Path | None = None,
) -> Path:
    """Resolve the local OAuth token storage path."""
    if explicit_path:
        return Path(explicit_path).expanduser().resolve()

    env_path = os.environ.get("YOUTUBE_TOKEN_FILE", "").strip()
    if env_path:
        candidate = Path(env_path).expanduser()
        if not candidate.is_absolute():
            candidate = (repo_root or REPO_ROOT) / candidate
        return candidate.resolve()

    root = repo_root or REPO_ROOT
    return (root / "faceless-toolkit" / ".secrets" / "youtube_token.json").resolve()


def save_token_file(credentials: Credentials, token_path: Path) -> Path:
    """Persist OAuth credentials JSON with owner-only permissions (0700 dir, 0600 file)."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(token_path.parent, 0o700)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    os.chmod(token_path, 0o600)
    return token_path


def _has_required_scopes(credentials: Credentials, required_scopes: Iterable[str]) -> bool:
    granted = set(credentials.scopes or [])
    if not granted:
        return True
    return set(required_scopes).issubset(granted)


def _extract_code_from_input(raw_input: str) -> str:
    value = raw_input.strip()
    if value.startswith("http://") or value.startswith("https://"):
        parsed = urlparse(value)
        codes = parse_qs(parsed.query).get("code")
        if codes:
            return codes[0]
    return value


def _run_interactive_flow(
    client_secret_path: Path,
    scopes: tuple[str, ...],
    no_browser: bool = False,
    manual: bool = False,
) -> Credentials:
    flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_path), list(scopes))
    if manual:
        flow.redirect_uri = "http://localhost"
        auth_url, _ = flow.authorization_url(access_type="offline", prompt="consent")
        print("Abra esta URL no navegador e autorize sua conta do YouTube:")
        print(auth_url)
        raw_response = input("Cole a URL completa de redirecionamento (ou o código): ")
        code = _extract_code_from_input(raw_response)
        flow.fetch_token(code=code)
        return flow.credentials

    return flow.run_local_server(
        port=0,
        open_browser=not no_browser,
        access_type="offline",
        prompt="consent",
    )


def authenticate(
    client_secret_path: str | Path | None = None,
    token_path: str | Path | None = None,
    scopes: tuple[str, ...] = YOUTUBE_SCOPES,
    no_browser: bool = False,
    manual: bool = False,
    force_reauth: bool = False,
) -> Credentials:
    """Load cached YouTube OAuth2 credentials, refresh if needed, or run desktop OAuth."""
    load_dotenv_defaults()
    resolved_secret = find_client_secret_file(client_secret_path)
    resolved_token = get_token_path(token_path)

    creds: Credentials | None = None
    if not force_reauth and resolved_token.is_file():
        creds = Credentials.from_authorized_user_file(str(resolved_token), list(scopes))
        if not _has_required_scopes(creds, scopes):
            creds = None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            save_token_file(creds, resolved_token)
            return creds
        except RefreshError:
            creds = None

    creds = _run_interactive_flow(
        client_secret_path=resolved_secret,
        scopes=scopes,
        no_browser=no_browser,
        manual=manual,
    )
    save_token_file(creds, resolved_token)
    return creds


def build_services(
    client_secret_path: str | Path | None = None,
    token_path: str | Path | None = None,
    no_browser: bool = False,
    manual: bool = False,
) -> YouTubeServices:
    """Authenticate and build YouTube Data v3, Analytics v2, and Reporting v1 clients."""
    creds = authenticate(
        client_secret_path=client_secret_path,
        token_path=token_path,
        no_browser=no_browser,
        manual=manual,
    )
    return YouTubeServices(
        data=build("youtube", "v3", credentials=creds, cache_discovery=False),
        analytics=build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False),
        reporting=build("youtubereporting", "v1", credentials=creds, cache_discovery=False),
        credentials=creds,
    )
