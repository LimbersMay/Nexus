import datetime
from typing import List, Literal, Optional

from models.base import CamelCaseModel


class ExpiringItem(CamelCaseModel):
    zone: str
    rule: str
    name: str
    path: str
    action: Literal['trash', 'delete']
    removal_date: datetime.date
    size_in_bytes: Optional[int]  # None if it could not be read


class RunStatus(CamelCaseModel):
    """What other programs can know about the last run. Raise the version if a field changes its meaning."""
    version: int = 1
    finished_at: datetime.datetime
    moved: int
    errors: int
    log_path: str
    expiring: List[ExpiringItem]
