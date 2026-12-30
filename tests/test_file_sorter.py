import sys
from pathlib import Path

import pytest

from services import file_operations
from tests.conftest import make_rule

PDF = make_rule("PDF", [".pdf"], "extension", folder="PDF", days=2)
IGNORE_UNFINISHED = make_rule("Unfinished", [r".*\.crdownload$"], "regex", "ignore")
CATCH_ALL = make_rule("Default", [".*"], "regex", "process_contents", "Other", days=2,
                      deleteEmptyAfterProcessing=True)


def test_moves_a_file_and_registers_it(make_zone):
    zone = make_zone([PDF])
    zone.add("a.pdf")

    zone.sort()

    assert zone.organized() == {"PDF/a.pdf": "x"}
    assert [item.rule_name_applied for item in zone.config.ordered_files] == ["PDF"]


def test_repeated_file_name_keeps_both_files(make_zone):
    zone = make_zone([PDF])
    for content in ("first", "second", "third"):
        zone.add("a.pdf", content)
        zone.sort()

    assert zone.organized() == {
        "PDF/a.pdf": "first", "PDF/a (1).pdf": "second", "PDF/a (2).pdf": "third",
    }
    # The registry must point to the files that really exist
    assert [item.name for item in zone.config.ordered_files] == ["a.pdf", "a (1).pdf", "a (2).pdf"]
    assert all(Path(item.path).is_file() for item in zone.config.ordered_files)


def test_repeated_names_inside_a_processed_folder_are_all_kept(make_zone, trash):
    zone = make_zone([CATCH_ALL])
    zone.add("project/a/index.html", "A")
    zone.add("project/b/index.html", "B")

    zone.sort()

    organized = zone.organized()
    assert set(organized) == {"Other/index.html", "Other/index (1).html"}
    assert set(organized.values()) == {"A", "B"}
    assert trash == ["project"]


def test_repeated_folder_name_keeps_both_folders(make_zone):
    zone = make_zone([make_rule("Projects", ["v*"], "glob", folder="Projects", days=2)])
    for content in ("first", "second"):
        zone.add("v1.2/notes.txt", content)
        zone.sort()

    assert zone.organized() == {
        "Projects/v1.2/notes.txt": "first", "Projects/v1.2 (1)/notes.txt": "second",
    }
    assert all(Path(item.path).is_dir() for item in zone.config.ordered_files)


def test_file_already_in_its_destination_is_not_renamed(make_zone):
    zone = make_zone([make_rule("PDF", [".pdf"], "extension", folder="..")])
    zone.add("a.pdf")

    zone.sort()

    assert (zone.source / "a.pdf").is_file()
    assert not (zone.source / "a (1).pdf").exists()


def test_folder_with_an_ignored_file_is_not_trashed(make_zone, trash):
    zone = make_zone([IGNORE_UNFINISHED, CATCH_ALL])
    unfinished = zone.add("download/movie.crdownload")
    zone.add("download/readme.txt")

    zone.sort()

    assert unfinished.is_file()
    assert zone.organized() == {"Other/readme.txt": "x"}
    assert trash == []


def test_folder_with_a_file_over_the_size_limit_is_not_trashed(make_zone, trash):
    zone = make_zone([CATCH_ALL], max_size_in_mb=1)
    big = zone.add("download/big.bin", "x" * 1024 * 1024)

    zone.sort()

    assert big.is_file()
    assert trash == []


def test_folder_is_not_trashed_when_a_move_fails(make_zone, trash, monkeypatch):
    zone = make_zone([CATCH_ALL])
    locked = zone.add("download/locked.txt")

    def failing_move(*_):
        raise PermissionError("file in use")

    monkeypatch.setattr(file_operations.shutil, "move", failing_move)
    zone.sort()

    assert locked.is_file()
    assert trash == []


def test_folder_left_with_only_empty_subfolders_is_trashed(make_zone, trash):
    zone = make_zone([CATCH_ALL])
    zone.add("download/sub/a.txt")

    zone.sort()

    assert trash == ["download"]


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows locks open files")
def test_file_open_in_another_program_does_not_pile_up_copies(make_zone):
    zone = make_zone([PDF])
    in_use = zone.add("a.pdf")

    with in_use.open():
        zone.sort()
        zone.sort()

    assert in_use.is_file()
    assert zone.organized() == {}
    assert zone.config.ordered_files == []
