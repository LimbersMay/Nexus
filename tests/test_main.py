import json
import logging
from datetime import date, timedelta
from pathlib import Path

import pytest

import main
import registry_checker
from tests.conftest import make_rule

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


def test_moved_files_are_logged_and_a_clean_run_reports_no_errors(app, notifications):
    main.main()

    assert "new.pdf" in read_log(app)
    assert "ERROR" not in read_log(app)
    assert not any("error" in message for message in notifications)


def test_invalid_settings_are_logged_and_notified(app, notifications):
    (app / "data/settings.json").write_text("{ not json", encoding="utf-8")

    main.main()

    assert "ERROR" in read_log(app)
    assert len(notifications) == 1
    assert "nexus.log" in notifications[0]


def test_expired_file_that_cannot_be_removed_does_not_stop_the_run(app, notifications, monkeypatch):
    zones = read_zones(app)
    expired = app / "One/Organized/PDF/expired.pdf"
    expired.parent.mkdir(parents=True)
    expired.write_text("x")
    zones[0]["orderedFiles"] = [{
        "name": expired.name, "path": str(expired), "ruleNameApplied": "PDF",
        "orderedDate": str(date.today() - timedelta(days=10)),
    }]
    write_settings(app, zones)

    def file_in_use(_):
        raise PermissionError("file in use")

    monkeypatch.setattr(registry_checker, "send2trash", file_in_use)
    main.main()

    assert (app / "One/Organized/PDF/new.pdf").is_file()
    assert (app / "Two/Organized/PDF/new.pdf").is_file()
    # It stays registered with its date, so the next run tries again
    assert "expired.pdf" in [item["name"] for item in read_zones(app)[0]["orderedFiles"]]
    assert "expired.pdf" in read_log(app)
    assert any("nexus.log" in message for message in notifications)


def test_a_zone_that_fails_does_not_stop_the_next_one(app, monkeypatch):
    original_check = main.Auditor.check_files
    calls = []

    def fail_the_first_time(self):
        calls.append(self)
        if len(calls) == 1:
            raise OSError("drive not available")
        original_check(self)

    monkeypatch.setattr(main.Auditor, "check_files", fail_the_first_time)
    main.main()

    assert (app / "Two/Organized/PDF/new.pdf").is_file()
    assert "drive not available" in read_log(app)
