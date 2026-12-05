"""Structured console + rotating file logger (prevents disk bloat)."""

import logging
from logging.handlers import RotatingFileHandler

from metrobike.config import SETTINGS


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    SETTINGS.log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("metrobike")
    if logger.handlers:
        return logger

    logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")

    console = logging.StreamHandler()
    console.setFormatter(fmt)

    file_handler = RotatingFileHandler(
        SETTINGS.log_dir / "metrobike.log",
        maxBytes=2 * 1024 * 1024,  # 2 MB per log file
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger
