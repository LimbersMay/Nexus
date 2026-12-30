import os
import time
from pathlib import Path

from models.app_config import RootConfig


class JsonConfigPersister:
    REPLACE_ATTEMPTS = 5
    SECONDS_BETWEEN_ATTEMPTS = 0.1

    def __init__(self, json_path, root_config: RootConfig):
        self.json_file_path = json_path
        self.root_config = root_config

    def save(self):
        """
        Write to a temporary file and swap it for the real one when it is complete.
        If the write is interrupted, the previous settings (and the rules in them) are still there.
        """
        target = Path(self.json_file_path).resolve()
        temporary = target.with_name(target.name + ".tmp")

        try:
            with open(temporary, 'w', encoding='utf-8') as json_file:
                json_file.write(self.root_config.model_dump_json(indent=4, by_alias=True))
                json_file.flush()
                os.fsync(json_file.fileno())

            self.__replace(temporary, target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    def __replace(self, temporary: Path, target: Path):
        # On Windows, an antivirus or an editor can block the file for a moment
        for attempt in range(1, self.REPLACE_ATTEMPTS + 1):
            try:
                os.replace(temporary, target)
                return
            except PermissionError:
                if attempt == self.REPLACE_ATTEMPTS:
                    raise
                time.sleep(self.SECONDS_BETWEEN_ATTEMPTS)


class DryRunConfigPersister(JsonConfigPersister):
    def save(self):
        """A dry run must leave the settings and the registry as they are."""
