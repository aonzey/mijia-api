"""MijiaApiApp - cross-platform HTTP bridge for mijia-api."""

from __future__ import annotations

__version__ = "1.0.0"
APP_NAME = "MijiaApiApp"

from .bridge import MijiaBridge  # noqa: E402
from .config import ServerConfig, load_config  # noqa: E402

__all__ = ["__version__", "APP_NAME", "MijiaBridge", "ServerConfig", "load_config"]
