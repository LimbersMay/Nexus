import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

import main
from services import file_operations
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

    monkeypatch.setattr(file_operations, "send2trash", file_in_use)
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


# --- Dry run ---

def snapshot(app: Path) -> dict[str, str | None]:
    """Everything on disk except the log: folders, files and their content."""
    return {p.relative_to(app).as_posix(): p.read_text(encoding="utf-8") if p.is_file() else None
            for p in app.rglob("*") if p.name != "nexus.log"}


def logged_actions(app: Path) -> list[tuple[str, str]]:
    """The (action, details) of each log line, written the same way for a dry run and for a real one."""
    actions = []
    for line in read_log(app).splitlines():
        match = re.search(r"INFO (?:\[DRY RUN\] Would )?(move|sen|delete)[dt]? (.*)", line, re.IGNORECASE)
        if match:
            actions.append((match[1].lower().replace("sen", "send"), match[2]))
    return actions


@pytest.fixture
def busy_app(app):
    """Repeated names, expired items, ignored files, and folders to move and to empty."""
    one = app / "One"
    zones = read_zones(app)
    zones[0]["rules"] = [
        make_rule("Unfinished", [r".*\.crdownload$"], "regex", "ignore"),
        make_rule("Projects", ["Project_*"], "glob", folder="Projects", days=2),
        make_rule("Notes", ["*.md"], "glob", folder="Notes", days=2, searchScope="recursive"),
        make_rule("Zip", [".zip"], "extension", folder="Zip",
                  lifecycle={"enabled": True, "action": "delete", "daysToKeep": 2}),
        PDF,
        make_rule("Default", [".*"], "regex", "process_contents", "Other", days=2, deleteEmptyAfterProcessing=True),
    ]
    files = [
        "Organized/PDF/new.pdf", "Organized/PDF/expired.pdf", "Organized/Zip/expired.zip", "Organized/Projects/Project_1/a.txt",
        "expired.pdf", "Project_1/a.txt", "web/a/index.html", "web/b/index.html", "web/readme.md",
        "half/movie.crdownload", "half/info.txt", "readme.md",
    ]
    for file in files:
        path = one / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(file, encoding="utf-8")
    zones[0]["orderedFiles"] = [
        {"name": Path(file).name, "path": str(one / file), "ruleNameApplied": rule,
         "orderedDate": str(date.today() - timedelta(days=10))}
        for file, rule in (("Organized/PDF/expired.pdf", "PDF"), ("Organized/Zip/expired.zip", "Zip"))
    ]
    write_settings(app, zones)
    return app


def test_dry_run_changes_nothing(busy_app):
    before = snapshot(busy_app)

    main.main(dry_run=True)

    assert snapshot(busy_app) == before


def test_dry_run_announces_exactly_what_the_real_run_does(busy_app):
    main.main(dry_run=True)
    planned = logged_actions(busy_app)
    (busy_app / "data/nexus.log").write_text("", encoding="utf-8")

    main.main()

    assert planned == logged_actions(busy_app)
    assert {action for action, _ in planned} == {"move", "send", "delete"}
    assert any("index (1).html" in details for _, details in planned)


def test_dry_run_only_notifies_a_summary(app, notifications):
    main.main(dry_run=True)

    assert len(notifications) == 1
    assert "2 items would be moved and 0 removed" in notifications[0]


def test_dry_run_flag():
    assert main.parse_arguments(["--dry-run"]).dry_run is True
    assert main.parse_arguments([]).dry_run is False
