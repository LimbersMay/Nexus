import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

import main
from helpers.lifecycle import removal_date
from services.status_writer import find_expiring_items
from tests.conftest import PDF, make_rule, read_log


def read_status(state_folder: Path) -> dict:
    return json.loads((state_folder / "Nexus" / "status.json").read_text(encoding="utf-8"))


def lifecycle(action: str, days: int) -> dict:
    return {"enabled": True, "action": action, "daysToKeep": days}


def test_a_run_publishes_its_result_and_what_expires_soon(app, state_folder):
    main.main()

    status = read_status(state_folder)
    finished_at = datetime.fromisoformat(status.pop("finishedAt"))
    assert timedelta(0) <= datetime.now(timezone.utc) - finished_at < timedelta(minutes=1)
    assert status == {
        "version": 1,
        "moved": 2,
        "errors": 0,
        "logPath": str(app / "data" / "nexus.log"),
        "expiring": [{
            "zone": zone,
            "rule": "PDF",
            "name": "new.pdf",
            "path": str(app / zone / "Organized/PDF/new.pdf"),
            "action": "trash",
            "removalDate": str(date.today() + timedelta(days=3)),
            "sizeInBytes": 1,
        } for zone in ("One", "Two")],
    }


def test_a_dry_run_does_not_publish_anything(app, state_folder):
    main.main(dry_run=True)

    assert list(state_folder.iterdir()) == []


def test_invalid_settings_are_published_as_an_error(app, state_folder):
    main.main()
    (app / "data/settings.json").write_text("{ not json", encoding="utf-8")

    main.main()

    status = read_status(state_folder)
    assert (status["errors"], status["moved"], status["expiring"]) == (1, 0, [])


def test_a_status_that_cannot_be_written_does_not_stop_the_run(app, state_folder, notifications):
    (state_folder / "Nexus").write_text("a file where the folder should be")

    main.main()

    assert (app / "Two/Organized/PDF/new.pdf").is_file()
    assert "status" in read_log(app)
    assert any("error" in message for message in notifications)


def test_items_are_sorted_by_date_and_far_ones_are_left_out(make_zone):
    zone = make_zone([
        make_rule("Far", [".far"], "extension", folder="Far", days=7),
        make_rule("Later", [".later"], "extension", folder="Later", days=6),
        make_rule("Soon", [".soon"], "extension", folder="Soon", days=0),
        make_rule("Kept", [".kept"], "extension", folder="Kept"),
    ])
    for extension in ("far", "later", "soon", "kept"):
        zone.add(f"a.{extension}")
    zone.sort()

    assert [item.name for item in find_expiring_items([zone.config])] == ["a.soon", "a.later"]


def test_folders_are_announced_with_their_size_and_going_to_the_trash(make_zone):
    zone = make_zone([
        make_rule("Projects", ["Project_*"], "glob", folder="Projects", lifecycle=lifecycle("delete", 1)),
        make_rule("Zip", [".zip"], "extension", folder="Zip", lifecycle=lifecycle("delete", 1)),
    ])
    zone.add("Project_1/a.txt", "123")
    zone.add("Project_1/src/b.txt", "12345")
    zone.add("a.zip", "12")
    zone.sort()

    items = {item.name: (item.action, item.size_in_bytes) for item in find_expiring_items([zone.config])}

    assert items == {"Project_1": ("trash", 8), "a.zip": ("delete", 2)}


def test_items_that_are_no_longer_on_disk_are_left_out(make_zone):
    zone = make_zone([PDF])
    zone.add("a.pdf")
    zone.sort()
    (zone.destination / "PDF/a.pdf").unlink()

    assert find_expiring_items([zone.config]) == []


@pytest.mark.parametrize("days", [0, 1, 5])
def test_items_are_removed_exactly_on_the_announced_date(make_zone, days):
    zone = make_zone([make_rule("PDF", [".pdf"], "extension", folder="PDF", days=days)])
    zone.add("a.pdf")
    zone.sort()
    item, policy = zone.config.ordered_files[0], zone.config.rules[0].lifecycle
    days_left = (removal_date(item, policy) - date.today()).days

    zone.age_registry(days_left - 1)
    zone.audit()
    assert zone.organized() != {}

    zone.age_registry(1)
    zone.audit()
    assert zone.organized() == {}


def test_a_huge_number_of_days_means_never(make_zone):
    zone = make_zone([make_rule("PDF", [".pdf"], "extension", folder="PDF", days=999_999_999)])
    zone.add("a.pdf")
    zone.sort()

    zone.audit()

    assert zone.organized() == {"PDF/a.pdf": "x"}
    assert find_expiring_items([zone.config]) == []
