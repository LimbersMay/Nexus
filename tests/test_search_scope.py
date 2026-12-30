import os

import pytest

from tests.conftest import make_rule

SURFACE_PDF = make_rule("PDF", [".pdf"], "extension", folder="PDF")
RECURSIVE_TEMP = make_rule("Temp", ["**/temp/*.pdf"], "glob", folder="Temp", searchScope="recursive")
CATCH_ALL = make_rule("Default", [".*"], "regex", "process_contents", "Other")


def test_surface_rule_does_not_hide_a_later_recursive_rule(make_zone):
    zone = make_zone([SURFACE_PDF, RECURSIVE_TEMP])
    zone.add("top.pdf")
    zone.add("work/temp/deep.pdf")
    other = zone.add("work/other.pdf")

    zone.sort()

    assert set(zone.organized()) == {"PDF/top.pdf", "Temp/deep.pdf"}
    assert other.is_file()


def test_surface_rule_does_not_hide_a_later_recursive_rule_for_folders(make_zone):
    zone = make_zone([
        make_rule("Top", ["build*"], "glob", folder="Top"),
        make_rule("Deep", ["build*"], "glob", folder="Deep", searchScope="recursive"),
    ])
    zone.add("build1/a.txt")
    zone.add("work/build2/b.txt")

    zone.sort()

    assert set(zone.organized()) == {"Top/build1/a.txt", "Deep/build2/b.txt"}


def test_ignore_rules_protect_items_at_any_depth(make_zone):
    zone = make_zone([
        make_rule("Personal", ["^Personal$"], "regex", "ignore"),
        make_rule("Unfinished", [r".*\.part\.pdf$"], "regex", "ignore"),
        make_rule("PDF", [".pdf"], "extension", folder="PDF", searchScope="recursive"),
    ])
    protected = [zone.add("work/Personal/a.pdf"), zone.add("work/b.part.pdf")]
    zone.add("work/c.pdf")

    zone.sort()

    assert set(zone.organized()) == {"PDF/c.pdf"}
    assert all(path.is_file() for path in protected)


def test_contents_of_a_processed_folder_follow_the_surface_rules(make_zone):
    zone = make_zone([SURFACE_PDF, CATCH_ALL])
    zone.add("download/sub/a.pdf")
    zone.add("download/sub/b.txt")

    zone.sort()

    assert set(zone.organized()) == {"PDF/a.pdf", "Other/b.txt"}


@pytest.mark.parametrize("rules, expected", [
    ([SURFACE_PDF], {"."}),
    ([SURFACE_PDF, make_rule("Ignore", ["x"], "regex", "ignore", searchScope="recursive")], {"."}),
    ([SURFACE_PDF, RECURSIVE_TEMP], {".", "work", "work/deep"}),
])
def test_subfolders_are_only_searched_when_a_rule_needs_it(make_zone, monkeypatch, rules, expected):
    zone = make_zone(rules)
    zone.add("work/deep/a.txt")
    walk = os.walk
    visited = set()

    def recording_walk(*args, **kwargs):
        for step in walk(*args, **kwargs):
            visited.add(os.path.relpath(step[0], zone.source).replace(os.sep, "/"))
            yield step

    monkeypatch.setattr(os, "walk", recording_walk)
    zone.sort()

    assert visited == expected
