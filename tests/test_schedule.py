from datetime import datetime

import pytest
from pydantic import ValidationError

from main import is_zone_allowed_to_run
from models.models import ScheduleConfig

MONDAY = "2026-12-28"
TUESDAY = "2026-12-29"


def schedule(**values) -> ScheduleConfig:
    return ScheduleConfig.model_validate({"enabled": True, **values})


def is_allowed(config, day, time="12:00") -> bool:
    return is_zone_allowed_to_run(config, datetime.fromisoformat(f"{day} {time}"))


def test_without_an_enabled_schedule_the_zone_always_runs():
    assert is_allowed(None, MONDAY)
    assert is_allowed(schedule(enabled=False, allowedDays=["Tuesday"]), MONDAY)
    assert is_allowed(schedule(), MONDAY)


def test_only_runs_on_the_allowed_days():
    config = schedule(allowedDays=["Monday"])

    assert is_allowed(config, MONDAY)
    assert not is_allowed(config, TUESDAY)


@pytest.mark.parametrize("time, expected", [
    ("08:59", False), ("09:00", True), ("18:00", True), ("18:01", False),
])
def test_only_runs_inside_the_time_window(time, expected):
    assert is_allowed(schedule(startTime="09:00", endTime="18:00"), MONDAY, time) is expected


@pytest.mark.parametrize("time, expected", [
    ("21:59", False), ("22:00", True), ("23:59", True), ("00:00", True), ("06:00", True), ("06:01", False),
])
def test_time_window_can_span_midnight(time, expected):
    assert is_allowed(schedule(startTime="22:00", endTime="06:00"), MONDAY, time) is expected


def test_day_names_ignore_case():
    assert schedule(allowedDays=["monday", "FRIDAY"]).allowed_days == ["Monday", "Friday"]


@pytest.mark.parametrize("day", ["lunes", "Mon", "Mondey", ""])
def test_unknown_day_is_rejected(day):
    with pytest.raises(ValidationError, match="Monday"):
        schedule(allowedDays=[day])


@pytest.mark.parametrize("values", [{"startTime": "09:00"}, {"endTime": "18:00"}])
def test_a_time_window_needs_both_ends(values):
    with pytest.raises(ValidationError, match="startTime and endTime"):
        schedule(**values)
