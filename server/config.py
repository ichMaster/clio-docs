"""Configuration from the environment; the variables are listed in ARCHITECTURE.md."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from server.services.passwords import is_password_hash

DEFAULT_PORTS = {"http": 80, "https": 443}
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class ConfigError(Exception):
    """A variable is missing or wrong. The message names it and never contains its value."""


@dataclass(frozen=True)
class Settings:
    public_url: str  # exactly what a browser sends as `Origin`
    data_dir: Path
    password_hash: str = field(repr=False)

    @property
    def is_https(self) -> bool:
        return self.public_url.startswith("https://")


def _origin(url: str) -> str:
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        host, port = None, None
        parts = urlsplit("")
    if not host or parts.scheme not in DEFAULT_PORTS or parts.username is not None:
        raise ConfigError("CLIO_PUBLIC_URL must be an address such as https://docs.example.com")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ConfigError("CLIO_PUBLIC_URL must not have a path")
    if parts.scheme == "http" and host not in LOOPBACK:
        raise ConfigError("CLIO_PUBLIC_URL must start with https://, except on this computer")
    host = f"[{host}]" if ":" in host else host
    is_default = port is None or port == DEFAULT_PORTS[parts.scheme]
    return f"{parts.scheme}://{host}" + ("" if is_default else f":{port}")


def load_settings(environment: Mapping[str, str]) -> Settings:
    names = ("CLIO_PUBLIC_URL", "CLIO_DATA_DIR", "CLIO_PASSWORD_HASH")
    values = {name: environment.get(name, "").strip() for name in names}
    missing = [name for name in names if not values[name]]
    if missing:
        raise ConfigError(f"not set: {', '.join(missing)}")
    if not is_password_hash(values["CLIO_PASSWORD_HASH"]):
        raise ConfigError(
            "CLIO_PASSWORD_HASH is not a hash made by `python -m server.hash_password`"
        )
    return Settings(
        public_url=_origin(values["CLIO_PUBLIC_URL"]),
        data_dir=Path(values["CLIO_DATA_DIR"]),
        password_hash=values["CLIO_PASSWORD_HASH"],
    )
