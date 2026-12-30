from pathlib import Path

import pytest
from pydantic import ValidationError

from helpers.config_loader import load_config
from models.models import SortingRule
from tests.conftest import make_rule

ROOT = Path(__file__).parent.parent


def test_example_config_loads():
    assert load_config(str(ROOT / "data" / "settings.example.json")).zones


def test_search_scope_is_optional_and_defaults_to_surface():
    rule = make_rule("PDF", [".pdf"], "extension", folder="PDF")
    del rule["searchScope"]

    assert SortingRule.model_validate(rule).search_scope == "surface"


def test_misspelled_search_scope_is_rejected():
    with pytest.raises(ValidationError, match="searchScope"):
        SortingRule.model_validate(make_rule("PDF", [".pdf"], "extension", searchScope="recursve"))


@pytest.mark.parametrize("scope, expected", [
    ("surface", {"PDF/top.pdf"}),
    ("recursive", {"PDF/top.pdf", "PDF/deep.pdf"}),
])
def test_search_scope_decides_if_subfolders_are_searched(make_zone, scope, expected):
    zone = make_zone([make_rule("PDF", [".pdf"], "extension", folder="PDF", searchScope=scope)])
    zone.add("top.pdf")
    zone.add("sub/folder/deep.pdf")

    zone.sort()

    assert set(zone.organized()) == expected
