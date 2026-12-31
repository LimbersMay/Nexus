"""When and how a registered item is removed. The auditor and the status file must always agree on it."""
from datetime import date, timedelta
from pathlib import Path
from typing import List, Literal, Optional

from models.models import LifecyclePolicy, OrderedFile, SortingRule


def find_active_policy(item: OrderedFile, rules: List[SortingRule]) -> Optional[LifecyclePolicy]:
    policy = next((rule.lifecycle for rule in rules if rule.rule_name == item.rule_name_applied), None)
    return policy if policy and policy.enabled else None


def removal_date(item: OrderedFile, policy: LifecyclePolicy) -> date:
    """The first day when the item is removed: it is kept for the whole of the days in its policy."""
    try:
        return item.ordered_date + timedelta(days=policy.days_to_keep + 1)
    except OverflowError:
        # A huge number of days is a way to say "never"
        return date.max


def removal_action(path: Path, policy: LifecyclePolicy) -> Literal['trash', 'delete']:
    # A folder may hold anything: it always goes to the trash, so it can be recovered
    return 'trash' if path.is_dir() else policy.action
