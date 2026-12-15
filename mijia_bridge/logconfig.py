"""Plain-text logging configuration for uvicorn.

Uvicorn 0.57 defaults ``use_colors=None``, which auto-detects a TTY and emits
ANSI colour escape sequences (``\\x1b[32m`` ... ``\\x1b[0m``).  Windows'
legacy CMD console does not interpret those sequences, so they show up as
garbled text (``←[32m``).  Building a log config with ``use_colors=False``
forces uvicorn to write plain text on every platform.

The config is derived from uvicorn's own default so log levels, formats and
handler streams stay identical — only the colouring is disabled.
"""

from __future__ import annotations

import copy
from typing import Any

from uvicorn.config import LOGGING_CONFIG


def plain_log_config() -> dict[str, Any]:
    """Return uvicorn's default logging config with ANSI colours disabled."""
    cfg: dict[str, Any] = copy.deepcopy(LOGGING_CONFIG)
    formatters = cfg.get("formatters", {})
    for name in ("default", "access"):
        fmt = formatters.get(name)
        if isinstance(fmt, dict):
            fmt["use_colors"] = False
    return cfg
