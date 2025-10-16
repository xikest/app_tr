
import logging

_CONFIGURED = False

_LEVEL_MAP = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


def _resolve_level(level: str | int) -> int:
    if isinstance(level, str):
        return _LEVEL_MAP.get(level.lower(), logging.INFO)
    if isinstance(level, int):
        return level
    return logging.INFO


def setup_logging(level: str | int = "debug") -> logging.Logger:
    """Configure application logging and return a module-specific logger."""
    global _CONFIGURED

    log_level = _resolve_level(level)

    if not _CONFIGURED:
        logging.basicConfig(
            level=log_level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            handlers=[
                logging.FileHandler("app_tr.log"),
                logging.StreamHandler(),
            ],
        )
        _CONFIGURED = True
        
        logging.getLogger().setLevel(log_level)
    return logging.getLogger(__name__)