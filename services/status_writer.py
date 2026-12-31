"""Publish the result of a run in a fixed place, so other programs (such as a desktop widget) can show it."""
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from helpers.atomic_write import write_atomically
from helpers.lifecycle import find_active_policy, removal_action, removal_date
from models.app_config import ZoneConfig
from models.status import ExpiringItem, RunStatus

logger = logging.getLogger("nexus.status")

DAYS_AHEAD = 7


def get_status_path() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Nexus" / "status.json"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "Nexus" / "status.json"


def write_status(zones: List[ZoneConfig], moved: int, errors: int, log_path: str) -> None:
    # The status is only informative: a failure here must not stop the run
    try:
        status = RunStatus(
            finished_at=datetime.now(timezone.utc),
            moved=moved,
            errors=errors,
            log_path=os.path.abspath(log_path),
            expiring=find_expiring_items(zones),
        )
        path = get_status_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomically(path, status.model_dump_json(indent=4, by_alias=True))
    except Exception as e:
        logger.error("Error writing the status file: %s", e)


def find_expiring_items(zones: List[ZoneConfig]) -> List[ExpiringItem]:
    """The items that will be removed in the next days, the first ones to go first."""
    last_day = date.today() + timedelta(days=DAYS_AHEAD)
    items = []

    for zone in zones:
        for item in zone.ordered_files:
            policy = find_active_policy(item, zone.rules)
            if policy is None or removal_date(item, policy) > last_day:
                continue

            path = Path(item.path)
            if not path.exists():
                continue

            items.append(ExpiringItem(
                zone=zone.zone_name,
                rule=item.rule_name_applied,
                name=item.name,
                path=item.path,
                action=removal_action(path, policy),
                removal_date=removal_date(item, policy),
                size_in_bytes=_get_size(path),
            ))

    return sorted(items, key=lambda item: item.removal_date)


def _get_size(path: Path) -> Optional[int]:
    def raise_error(error: OSError):
        raise error

    try:
        if not path.is_dir():
            return path.stat().st_size
        return sum(os.lstat(os.path.join(root, file)).st_size
                   for root, _, files in os.walk(path, onerror=raise_error)
                   for file in files)
    except OSError:
        return None
