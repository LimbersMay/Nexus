import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


class ErrorCounter(logging.Handler):
    """Count the errors of a run, to tell the user about them when it ends."""

    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.count = 0

    def emit(self, record: logging.LogRecord):
        self.count += 1


def setup_logging(log_path: str) -> ErrorCounter:
    """
    Send the application log to a file (3 backups of 1 MB each) and to the console, if there is one.
    The .exe is built without a console, so the file is the only place where its errors can be seen.
    """
    logger = logging.getLogger("nexus")
    logger.setLevel(logging.INFO)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    error_counter = ErrorCounter()
    logger.addHandler(error_counter)

    handlers = []
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())

    file_error = None
    try:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(log_path, maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"))
    except OSError as e:
        file_error = e

    for handler in handlers:
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)

    if file_error:
        logger.error("The log file %s cannot be written: %s", log_path, file_error)

    return error_counter
