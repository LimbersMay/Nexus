import pytest

from tests.conftest import make_rule

PDF = make_rule("PDF", [".pdf"], "extension", folder="PDF", days=2)
WORK = make_rule("Work", ["work_*"], "glob", folder="Work", days=2)


def test_expired_file_is_trashed_and_unregistered(make_zone, trash):
    zone = make_zone([PDF])
    zone.add("a.pdf")
    zone.sort()

    zone.age_registry(2)
    zone.audit()
    assert trash == []

    zone.age_registry(1)
    zone.audit()
    assert trash == ["a.pdf"]
    assert zone.config.ordered_files == []


def test_new_file_does_not_inherit_the_expiry_of_an_older_namesake(make_zone, trash):
    zone = make_zone([PDF])
    zone.add("a.pdf", "old")
    zone.sort()
    zone.age_registry(2)
    zone.add("a.pdf", "new")
    zone.sort()

    zone.age_registry(1)
    zone.audit()

    assert zone.organized() == {"PDF/a (1).pdf": "new"}


def test_registering_the_same_path_again_replaces_the_old_entry(make_zone):
    zone = make_zone([PDF])
    zone.add("a.pdf")
    zone.sort()
    zone.age_registry(2)

    # The user deletes the file by hand and downloads it again before any audit
    (zone.destination / "PDF/a.pdf").unlink()
    zone.add("a.pdf", "new")
    zone.sort()
    zone.age_registry(1)
    zone.audit()

    assert zone.organized() == {"PDF/a.pdf": "new"}
    assert len(zone.config.ordered_files) == 1


def test_only_the_missing_file_is_unregistered_when_names_repeat(make_zone):
    zone = make_zone([PDF, WORK])
    first = zone.destination / "PDF/same.pdf"
    second = zone.destination / "Work/same.pdf"
    for path in (first, second):
        path.parent.mkdir()
        path.write_text("x")
    zone.audit()
    assert len(zone.config.ordered_files) == 2

    second.unlink()
    zone.audit()

    assert [item.path for item in zone.config.ordered_files] == [str(first)]


@pytest.mark.parametrize("action", ["trash", "delete"])
def test_expired_folder_always_goes_to_the_trash(make_zone, trash, action):
    zone = make_zone([make_rule("Projects", ["Project_*"], "glob", folder="Projects",
                                lifecycle={"enabled": True, "action": action, "daysToKeep": 2})])
    zone.add("Project_1/a.txt")
    zone.add("Project_1/src/b.txt")
    zone.sort()
    assert [item.rule_name_applied for item in zone.config.ordered_files] == ["Projects"]

    zone.age_registry(2)
    zone.audit()
    assert trash == []

    zone.age_registry(1)
    zone.audit()
    assert trash == ["Project_1"]
    assert zone.organized() == {}
    assert zone.config.ordered_files == []


def test_expired_file_with_the_delete_action_is_removed_permanently(make_zone, trash):
    zone = make_zone([make_rule("Zip", [".zip"], "extension", folder="Zip",
                                lifecycle={"enabled": True, "action": "delete", "daysToKeep": 2})])
    zone.add("a.zip")
    zone.sort()

    zone.age_registry(3)
    zone.audit()

    assert zone.organized() == {}
    assert trash == []


def test_folder_without_an_active_lifecycle_is_kept(make_zone, trash):
    zone = make_zone([make_rule("Projects", ["Project_*"], "glob", folder="Projects")])
    zone.add("Project_1/a.txt")
    zone.sort()

    zone.audit()
    zone.age_registry(100)
    zone.audit()

    assert zone.organized() == {"Projects/Project_1/a.txt": "x"}
    assert trash == []
