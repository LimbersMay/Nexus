import datetime
from pathlib import Path
from typing import Literal, Optional, List

from pydantic import field_validator, model_validator

from models.base import CamelCaseModel

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class GlobalSettings(CamelCaseModel):
    max_size_in_mb: int

    def convert_mb_to_bytes(cls, data: int) -> int:
        return data * 1024 * 1024


class LifecyclePolicy(CamelCaseModel):
    enabled: bool = True
    action: Literal['trash', 'delete'] = 'trash'
    days_to_keep: int = 30


class OrderedFile(CamelCaseModel):
    name: str
    ordered_date: datetime.date
    path: str

    rule_name_applied: str


class PathConfig(CamelCaseModel):
    source_path: Path
    destination_path: Path

    @field_validator('source_path')
    def validate_source_path(cls, v):
        if not v.name:
            raise ValueError('Source path cannot be empty')
        return v

    @field_validator('destination_path')
    def validate_destination_path(cls, v):
        if not v.name:
            raise ValueError('Destination path cannot be empty')
        return v

class ScheduleConfig(CamelCaseModel):
    enabled: bool = False
    allowed_days: Optional[List[str]] = None
    start_time: Optional[datetime.time] = None
    end_time: Optional[datetime.time] = None

    @field_validator('allowed_days')
    def validate_allowed_days(cls, v):
        # A misspelled day would never match, and the zone would silently stop running
        days = [day.capitalize() for day in v or []]
        unknown_days = [day for day in days if day not in WEEKDAYS]
        if unknown_days:
            raise ValueError(f"Unknown days: {unknown_days}. Use: {', '.join(WEEKDAYS)}")
        return days or None

    @model_validator(mode='after')
    def validate_time_window(self):
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError('startTime and endTime must be set together')
        return self


class SortingRule(CamelCaseModel):
    rule_name: str
    patterns: list[str]
    lifecycle: Optional[LifecyclePolicy] = None
    destination_folder: Optional[str] = None
    match_by: Literal['extension', 'regex', 'glob']
    handling_strategy: Literal['process_contents', 'move', 'ignore'] = 'move'
    search_scope: Literal['surface', 'recursive'] = 'surface'

    """Defines """
    delete_empty_after_processing: bool = False
