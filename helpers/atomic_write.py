import os
import time
from pathlib import Path

REPLACE_ATTEMPTS = 5
SECONDS_BETWEEN_ATTEMPTS = 0.1


def write_atomically(path: Path, text: str) -> None:
    """
    Write to a temporary file and swap it for the real one when it is complete.
    If the write is interrupted the previous content is still there, and nobody reads a half-written file.
    """
    target = path.resolve()
    temporary = target.with_name(target.name + ".tmp")

    try:
        with open(temporary, 'w', encoding='utf-8') as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())

        _replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _replace(temporary: Path, target: Path) -> None:
    # On Windows, an antivirus or an editor can block the file for a moment
    for attempt in range(1, REPLACE_ATTEMPTS + 1):
        try:
            os.replace(temporary, target)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS:
                raise
            time.sleep(SECONDS_BETWEEN_ATTEMPTS)
