"""Cross-platform configuration for MijiaApiApp.

Resolution order (later wins): built-in defaults -> config file -> environment
variables -> explicit overrides passed to :func:`load_config`.
"""

from __future__ import annotations

import json
import os
import platform
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Optional

from . import securestore

APP_NAME = "MijiaApiApp"
ENV_PREFIX = "MIJIA_APP_"


def default_data_dir() -> Path:
    """Per-OS writable data directory (auth caches, config, logs)."""
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        return base / APP_NAME
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    # Linux, Android/Termux, BSD
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "mijia-api-app"


def default_auth_path() -> Path:
    """Upstream-compatible default so existing logins keep working."""
    return Path.home() / ".config" / "mijia-api" / "auth.json"


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8787
    auth_path: Path = field(default_factory=default_auth_path)
    data_dir: Path = field(default_factory=default_data_dir)
    api_key: Optional[str] = None
    cors_origins: list[str] = field(default_factory=lambda: ["*"])
    log_level: str = "INFO"
    devices_cache_ttl: int = 120
    auth_check_ttl: int = 60
    action_delay: float = 0.2
    # --- Long-text TTS (小爱音箱 play-text) ---
    # MIoT rejects play-text payloads above ~3900 UTF-8 bytes (~1300 Chinese
    # chars) with code -704002000.  We split longer text into chunks so a
    # whole news article can be read instead of failing outright.
    tts_max_chars: int = 400          # max characters per chunk (conservative)
    tts_max_bytes: int = 1100         # max UTF-8 bytes per chunk (hard cap)
    tts_gap_sec: float = 0.35         # extra pause between chunks
    tts_chars_per_sec: float = 4.5    # speech rate estimate for gap timing
    tts_max_chunks: int = 100         # safety cap to bound very long requests
    reload: bool = False

    @property
    def config_path(self) -> Path:
        return self.data_dir / "config.json"

    def public_dict(self) -> dict[str, Any]:
        """Safe representation (never leaks the API key)."""
        data = asdict(self)
        data["api_key"] = bool(self.api_key)
        for key in ("auth_path", "data_dir"):
            data[key] = str(data[key])
        return data

    def save(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        payload["auth_path"] = str(self.auth_path)
        payload["data_dir"] = str(self.data_dir)
        # Never persist the API key in clear text.  seal() is idempotent and
        # keeps the Android Keystore token (enc:v1:) untouched.
        payload["api_key"] = securestore.seal(self.api_key or "", self.data_dir)
        self.config_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return self.config_path


def _coerce(value: Any, target_type: Any) -> Any:
    if target_type is Path:
        return Path(str(value)).expanduser()
    if target_type is bool:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if target_type is int:
        return int(value)
    if target_type is float:
        return float(value)
    if target_type is list:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return list(value)
    if target_type is Optional[str]:
        return None if value in (None, "") else str(value)
    if target_type is str:
        return str(value)
    return value


def _field_types() -> dict[str, Any]:
    # ``from __future__ import annotations`` turns annotations into strings, so
    # resolve them through get_type_hints before coercion.
    from typing import get_type_hints

    hints = get_type_hints(ServerConfig)
    result: dict[str, Any] = {}
    for f in fields(ServerConfig):
        result[f.name] = hints.get(f.name, str)
    return result


def load_config(
    config_file: Optional[Path] = None,
    env: Optional[dict[str, str]] = None,
    **overrides: Any,
) -> ServerConfig:
    """Build a :class:`ServerConfig` from defaults, file, env and overrides."""
    cfg = ServerConfig()
    environ = dict(os.environ if env is None else env)

    # Resolve the config file against the effective data directory, which may
    # come from env vars or overrides rather than the built-in default.
    raw_dir = overrides.get("data_dir") or environ.get(ENV_PREFIX + "DATA_DIR")
    base_dir = Path(raw_dir).expanduser() if raw_dir else cfg.data_dir
    path = Path(config_file) if config_file else base_dir / "config.json"
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        types = _field_types()
        for name, value in raw.items():
            if name in types and value not in (None, ""):
                # api_key in config.json is an encrypted token; decrypt it to
                # plaintext so the rest of the app sees the real key. Legacy
                # plaintext values pass through unseal() unchanged.
                if name == "api_key":
                    value = securestore.unseal(str(value), base_dir)
                    if not value:
                        continue  # undecryptable -> treat as no key
                setattr(cfg, name, _coerce(value, types[name]))

    types = _field_types()
    for name, ftype in types.items():
        env_name = ENV_PREFIX + name.upper()
        if env_name in environ:
            setattr(cfg, name, _coerce(environ[env_name], ftype))

    for name, value in overrides.items():
        if value is not None and hasattr(cfg, name):
            setattr(cfg, name, _coerce(value, types.get(name, type(value))))

    if cfg.cors_origins == ["*"] and cfg.api_key:
        # Keep permissive default but document it in the startup banner.
        pass
    return cfg


def platform_name() -> str:
    system = platform.system()
    return {
        "Windows": "windows",
        "Darwin": "macos",
        "Linux": "linux",
    }.get(system, system.lower())
