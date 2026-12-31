import datetime
import json
import logging
import shutil
from pathlib import Path

import pytest

import file_sorter
import main
import registry_checker
from models.app_config import ZoneConfig
from services import file_operations
from services.file_operations import RealFileOperations
from services.notification_service import SilentNotificationService
from services.ordered_files_repository import ConfigOrderedFilesRepository
from services.path_repository import ConfigPathRepository
from services.settings_repository import ConfigSettingsRepository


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
                               SilentNotificationService(), self.config, RealFileOperations()).sort()

    def audit(self):
        registry_checker.Auditor(self.paths, self.registry, self.settings,
                                 SilentNotificationService(), self.config, RealFileOperations()).check_files()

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

    monkeypatch.setattr(file_operations, "send2trash", fake_send2trash)
    return sent


@pytest.fixture(autouse=True)
def state_folder(tmp_path_factory, monkeypatch) -> Path:
    """Where the status file goes: tests must never write the one of the user."""
    folder = tmp_path_factory.mktemp("state")
    monkeypatch.setenv("LOCALAPPDATA", str(folder))
    monkeypatch.setenv("XDG_STATE_HOME", str(folder))
    return folder


# --- The whole application ---

PDF = make_rule("PDF", [".pdf"], "extension", folder="PDF", days=2)


@pytest.fixture
def notifications(monkeypatch):
    sent = []

    class FakeNotifications:
        def send_notification(self, message):
            sent.append(message)

    monkeypatch.setattr(main, "PlyerNotificationService", FakeNotifications)
    return sent


@pytest.fixture
def app(tmp_path, monkeypatch, notifications):
    """An application folder with two zones, "One" and "Two". Each one has a PDF waiting to be sorted."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").mkdir()

    zones = []
    for name in ("One", "Two"):
        source = tmp_path / name
        source.mkdir()
        (source / "new.pdf").write_text("x")
        zones.append({
            "zoneName": name,
            "paths": {"sourcePath": str(source), "destinationPath": str(source / "Organized")},
            "settings": {"maxSizeInMb": 100},
            "rules": [PDF],
            "orderedFiles": [],
        })
    write_settings(tmp_path, zones)

    yield tmp_path

    logger = logging.getLogger("nexus")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def write_settings(app: Path, zones: list[dict]):
    (app / "data/settings.json").write_text(json.dumps({"zones": zones}), encoding="utf-8")


def read_zones(app: Path) -> list[dict]:
    return json.loads((app / "data/settings.json").read_text(encoding="utf-8"))["zones"]


def read_log(app: Path) -> str:
    return (app / "data/nexus.log").read_text(encoding="utf-8")
