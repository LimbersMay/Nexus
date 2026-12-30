import pytest

from tests.conftest import make_rule


def is_moved(make_zone, match_by, pattern, file, scope="surface") -> bool:
    zone = make_zone([make_rule("Rule", [pattern], match_by, folder="Matched", searchScope=scope)])
    zone.add(file)
    zone.sort()
    return bool(zone.organized())


@pytest.mark.parametrize("pattern, file, expected", [
    (".pdf", "a.pdf", True),
    (".pdf", "A.PDF", True),
    (".PDF", "a.pdf", True),
    (".gz", "a.tar.gz", True),
    (".tar.gz", "a.tar.gz", False),
    (".pdf", "a.pdf.txt", False),
    (".pdf", "pdf", False),
])
def test_extension(make_zone, pattern, file, expected):
    assert is_moved(make_zone, "extension", pattern, file) is expected


@pytest.mark.parametrize("pattern, file, expected", [
    ("report", "report_2026.txt", True),
    ("report", "my_report.txt", False),
    (".*report", "my_report.txt", True),
    ("^report$", "report_2026.txt", False),
    ("report", "REPORT.txt", False),
    ("(?i)report", "REPORT.txt", True),
    (r".*S\d{2}E\d{2}.*", "Show.S01E05.mkv", True),
])
def test_regex_is_anchored_to_the_start_of_the_name(make_zone, pattern, file, expected):
    assert is_moved(make_zone, "regex", pattern, file) is expected


@pytest.mark.parametrize("pattern, file, expected", [
    ("*.log", "a.log", True),
    ("Project_*", "Project_1.txt", True),
    ("Project_*", "My_Project_1.txt", False),
    ("backup_????-??-??", "backup_2026-02-07", True),
    ("backup_????-??-??", "backup_2026-2-7", False),
])
def test_glob_on_the_name(make_zone, pattern, file, expected):
    assert is_moved(make_zone, "glob", pattern, file) is expected


@pytest.mark.parametrize("pattern, file, expected", [
    ("**/temp/*.pdf", "work/temp/a.pdf", True),
    ("**/temp/*.pdf", "work/other/a.pdf", False),
    ("work/*.pdf", "work/a.pdf", True),
])
def test_glob_on_the_path_inside_the_source(make_zone, pattern, file, expected):
    assert is_moved(make_zone, "glob", pattern, file, scope="recursive") is expected


def test_the_first_matching_rule_wins(make_zone):
    zone = make_zone([
        make_rule("Invoices", ["invoice.*"], "regex", folder="Invoices"),
        make_rule("PDF", [".pdf"], "extension", folder="PDF"),
    ])
    zone.add("invoice.pdf")
    zone.add("other.pdf")

    zone.sort()

    assert set(zone.organized()) == {"Invoices/invoice.pdf", "PDF/other.pdf"}


def test_extension_rules_do_not_apply_to_folders(make_zone):
    zone = make_zone([
        make_rule("Zip", [".zip"], "extension", folder="Zip"),
        make_rule("Default", [".*"], "regex", folder="Other"),
    ])
    zone.add("folder.zip/a.txt")
    zone.add("file.zip")

    zone.sort()

    assert set(zone.organized()) == {"Zip/file.zip", "Other/folder.zip/a.txt"}
