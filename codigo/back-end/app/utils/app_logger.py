import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.configuration.settings import settings


class AppLogger:
    def __init__(self, module_file: str, logger_file: str | None = None):
        modulo = Path(module_file).stem
        destino = settings.resolve_path(settings.log_dir) / (logger_file or f"{modulo}.log")
        destino.parent.mkdir(parents=True, exist_ok=True)

        self.logger = logging.getLogger(f"cvertex.{modulo}.{destino}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        if not self.logger.handlers:
            handler = RotatingFileHandler(
                destino, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self.logger.addHandler(handler)

    def info(self, msg: str, *args):
        self.logger.info(msg, *args)

    def warning(self, msg: str, *args):
        self.logger.warning(msg, *args)

    def error(self, msg: str, *args):
        self.logger.error(msg, *args)
