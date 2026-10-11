"""앱 실행 로그를 로컬 파일에 남기는 설정."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


_HANDLER_MARKER = "korean-tutor-assistant-file"


def configure_logging(log_path: str | os.PathLike[str] | None = None) -> Path:
    """중복 없이 파일 로그를 설치하고 실제 로그 경로를 반환한다."""
    configured = log_path or os.environ.get(
        "KTA_LOG_FILE", "logs/korean-tutor-assistant.log"
    )
    path = Path(configured).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if any(getattr(handler, "_kta_marker", "") == _HANDLER_MARKER
           for handler in root.handlers):
        return path

    handler = RotatingFileHandler(
        path,
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler._kta_marker = _HANDLER_MARKER  # type: ignore[attr-defined]
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    ))
    root.addHandler(handler)
    logging.captureWarnings(True)
    logging.getLogger(__name__).info("logging configured path=%s", path)
    return path
