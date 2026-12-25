"""Configuration from the environment; the variables are listed in ARCHITECTURE.md."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from server.services.passwords import is_password_hash

DEFAULT_PORTS = {"http": 80, "https": 443}
LOOPBACK = ("127.0.0.1", "localhost", "::1")
# Requests for CLIO_HOME_URL arrive on a port of their own; see server/listening.py.
HOME_PORT = 8221
TIRO_MODEL = "claude-opus-5-6"  # (A12)


class ConfigError(Exception):
    """A variable is missing or wrong. The message names it and never contains its value."""


@dataclass(frozen=True)
class Settings:
    public_url: str  # exactly what a browser sends as `Origin`
    data_dir: Path
    password_hash: str = field(repr=False)
    backup_dir: Path
    home_url: str | None = None  # the second address, without HTTPS, in the home network
    tiro_model: str = TIRO_MODEL
    # The token itself is not needed here: the program of the Agent SDK reads it.
    has_claude_token: bool = False


def _origin(name: str, url: str) -> tuple[str, str, str]:
    """The address as a browser writes it in `Origin`, its scheme and its host."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        host, port = None, None
        parts = urlsplit("")
    if not host or parts.scheme not in DEFAULT_PORTS or parts.username is not None:
        raise ConfigError(f"{name} must be an address such as https://docs.example.com")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ConfigError(f"{name} must not have a path")
    is_default = port is None or port == DEFAULT_PORTS[parts.scheme]
    origin = f"{parts.scheme}://" + (f"[{host}]" if ":" in host else host)
    return origin + ("" if is_default else f":{port}"), parts.scheme, host


def _public_url(url: str) -> str:
    origin, scheme, host = _origin("CLIO_PUBLIC_URL", url)
    if scheme == "http" and host not in LOOPBACK:
        raise ConfigError("CLIO_PUBLIC_URL must start with https://, except on this computer")
    return origin


def _home_url(url: str) -> str:
    origin, scheme, host = _origin("CLIO_HOME_URL", url)
    try:
        address = ip_address(host)
        is_home = address.is_private and not address.is_unspecified
    except ValueError:
        is_home = False
    if scheme != "http" or not is_home:
        raise ConfigError(
            "CLIO_HOME_URL must be http:// and an IP address of the home network, "
            "such as http://192.168.1.10:8220"
        )
    return origin


def load_settings(environment: Mapping[str, str]) -> Settings:
    names = ("CLIO_PUBLIC_URL", "CLIO_DATA_DIR", "CLIO_PASSWORD_HASH")
    values = {name: environment.get(name, "").strip() for name in names}
    home_url = environment.get("CLIO_HOME_URL", "").strip()
    backup_dir = environment.get("CLIO_BACKUP_DIR", "").strip()
    missing = [name for name in names if not values[name]]
    if missing:
        raise ConfigError(f"not set: {', '.join(missing)}")
    if not is_password_hash(values["CLIO_PASSWORD_HASH"]):
        raise ConfigError(
            "CLIO_PASSWORD_HASH is not a hash made by `python -m server.hash_password`"
        )
    return Settings(
        public_url=_public_url(values["CLIO_PUBLIC_URL"]),
        data_dir=Path(values["CLIO_DATA_DIR"]),
        password_hash=values["CLIO_PASSWORD_HASH"],
        backup_dir=Path(backup_dir) if backup_dir else Path(values["CLIO_DATA_DIR"]) / "backups",
        home_url=_home_url(home_url) if home_url else None,
        tiro_model=environment.get("CLIO_TIRO_MODEL", "").strip() or TIRO_MODEL,
        has_claude_token=bool(environment.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip()),
    )
