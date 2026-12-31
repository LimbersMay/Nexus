from pathlib import Path

from helpers.atomic_write import write_atomically
from models.app_config import RootConfig


class JsonConfigPersister:
    def __init__(self, json_path, root_config: RootConfig):
        self.json_file_path = json_path
        self.root_config = root_config

    def save(self):
        write_atomically(Path(self.json_file_path), self.root_config.model_dump_json(indent=4, by_alias=True))


class DryRunConfigPersister(JsonConfigPersister):
    def save(self):
        """A dry run must leave the settings and the registry as they are."""
