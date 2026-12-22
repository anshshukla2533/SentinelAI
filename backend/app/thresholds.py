"""Per-service alert limits. A service without its own value uses the default."""

from typing import NamedTuple

from .models import Service


class Thresholds(NamedTuple):
    # Percentages. 100 turns the check off, because a full CPU is normal for some work.
    cpu_limit: int = 90
    memory_limit: int = 90
    disk_limit: int = 90
    # Error logs that may appear in one analysis window before they add risk.
    ignored_errors: int = 0
    # How far ahead a rising trend counts as a risk. 0 turns forecasts off.
    forecast_hours: int = 168


DEFAULTS = Thresholds()


def thresholds_for(service: Service | None) -> Thresholds:
    if service is None:
        return DEFAULTS
    own = {field: getattr(service, field) for field in Thresholds._fields}
    return DEFAULTS._replace(**{field: value for field, value in own.items() if value is not None})


def exceeds(value: float | None, limit: int) -> bool:
    return value is not None and limit < 100 and value >= limit
