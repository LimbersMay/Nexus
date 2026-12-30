import datetime
import shutil
from pathlib import Path

import pytest

import file_sorter
import registry_checker
from models.app_config import ZoneConfig
from services.notification_service import NotificationService
from services.ordered_files_repository import ConfigOrderedFilesRepository
from services.path_repository import ConfigPathRepository
from services.settings_repository import ConfigSettingsRepository


class SilentNotifications(NotificationService):
    def send_notification(self, message: str):
        pass


class InMemoryPersister:
    def save(self):
        pass


def make_rule(name, patterns, match_by, strategy="move", folder=None, days=None, **extra):
    return {
        "ruleName": name,
        "patterns": patterns,
        "matchBy": match_by,
        "handlingStrategy": strategy,
        "destinationFolder": folder,
        "searchScope": "surface",
        "lifecycle": None if days is None else {"enabled": True, "action": "trash", "daysToKeep": days},
        **extra,
    }


class Zone:
    """A real zone running over a temporary folder."""

    def __init__(self, base: Path, rules: list[dict], max_size_in_mb: int = 100):
        self.source = base / "source"
        self.destination = self.source / "Organized"
        self.destination.mkdir(parents=True)

        self.config = ZoneConfig.model_validate({
            "zoneName": "Test",
            "paths": {"sourcePath": str(self.source), "destinationPath": str(self.destination)},
            "settings": {"maxSizeInMb": max_size_in_mb},
            "rules": rules,
        })
        self.paths = ConfigPathRepository(self.config.paths)
        self.settings = ConfigSettingsRepository(self.config)
        self.registry = ConfigOrderedFilesRepository(self.config, InMemoryPersister())

    def sort(self):
        file_sorter.FileSorter(self.paths, self.settings, self.registry,
                               SilentNotifications(), self.config).sort()

    def audit(self):
        registry_checker.Auditor(self.paths, self.registry, self.settings,
                                 SilentNotifications(), self.config).check_files()

    def age_registry(self, days: int):
        for item in self.config.ordered_files:
            item.ordered_date -= datetime.timedelta(days=days)

    def add(self, relative_path: str, content: str = "x") -> Path:
        path = self.source / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def organized(self) -> dict[str, str]:
        return {p.relative_to(self.destination).as_posix(): p.read_text()
                for p in self.destination.rglob("*") if p.is_file()}


@pytest.fixture
def make_zone(tmp_path):
    return lambda rules, **kwargs: Zone(tmp_path, rules, **kwargs)


@pytest.fixture(autouse=True)
def trash(monkeypatch):
    """Replace the recycle bin: tests must never touch the real one."""
    sent = []

    def fake_send2trash(path):
        path = Path(path)
        sent.append(path.name)
        shutil.rmtree(path) if path.is_dir() else path.unlink()

    monkeypatch.setattr(file_sorter, "send2trash", fake_send2trash)
    monkeypatch.setattr(registry_checker, "send2trash", fake_send2trash)
    return sent
