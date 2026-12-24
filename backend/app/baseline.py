"""What is usual for a service at this time of day, learned from its own recent history.

For each of the last 14 days, take the average use within an hour of the current time. The usual
value is the median of those days. A service is unusual when its last 10 minutes are clearly above it.
"""

import statistics
import threading
import time
from datetime import datetime, timedelta
from typing import NamedTuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from .core.time import as_utc
from .models import Metric, Service

DAYS = 14
NEEDED_DAYS = 7
MIN_SAMPLES_PER_DAY = 5
RECENT = timedelta(minutes=10)
# A smaller rise is not worth waking anyone up for, however steady the service usually is.
SMALLEST_RISE = 15
CACHE_SECONDS = 600
FIELDS = {"cpu": "CPU", "memory": "Memory"}


class Usual(NamedTuple):
    value: float
    limit: float


class Baseline(NamedTuple):
    days: int
    cpu: Usual | None = None
    memory: Usual | None = None


_lock = threading.Lock()
_cache: dict[int, tuple[float, Baseline]] = {}


def usual(daily: list[float]) -> Usual:
    middle = statistics.median(daily)
    # The median distance from the median. One bad day hardly moves it. 1.4826 makes it comparable to a standard deviation.
    spread = 1.4826 * statistics.median(abs(value - middle) for value in daily)
    return Usual(round(middle, 1), round(middle + max(SMALLEST_RISE, 3 * spread), 1))


def learn(db: Session, service: Service, now: datetime) -> Baseline:
    daily = []
    for day in range(1, DAYS + 1):
        moment = now - timedelta(days=day)
        cpu, memory, samples = (
            db.query(func.avg(Metric.cpu), func.avg(Metric.memory), func.count(Metric.id))
            .filter(
                Metric.machine_id == service.machine_id,
                Metric.service_name == service.name,
                Metric.created_at >= moment - timedelta(hours=1),
                Metric.created_at <= moment + timedelta(hours=1),
            )
            .one()
        )
        if samples >= MIN_SAMPLES_PER_DAY:
            daily.append((cpu, memory))
    if len(daily) < NEEDED_DAYS:
        return Baseline(len(daily))
    return Baseline(len(daily), usual([item[0] for item in daily]), usual([item[1] for item in daily]))


def baseline_for(db: Session, service: Service, now: datetime) -> Baseline:
    """Agents ask every minute, but history changes slowly, so the answer is kept for ten minutes."""
    with _lock:
        cached = _cache.get(service.id)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    result = learn(db, service, now)
    with _lock:
        _cache[service.id] = (time.monotonic(), result)
    return result


def unusual_reasons(baseline: Baseline, metrics: list[Metric], now: datetime) -> list[str]:
    recent = [item for item in metrics if as_utc(item.created_at) >= now - RECENT]
    if not recent:
        return []
    reasons = []
    for field, label in FIELDS.items():
        expected = getattr(baseline, field)
        value = sum(getattr(item, field) for item in recent) / len(recent)
        if expected is not None and value > expected.limit:
            reasons.append(f"{label} is unusual at {value:.0f}%. Around this time it is usually {expected.value:.0f}%")
    return reasons


def describe(baseline: Baseline) -> dict:
    return {
        "days": baseline.days,
        "needed_days": NEEDED_DAYS,
        **{
            field: {"usual": expected.value, "limit": expected.limit} if (expected := getattr(baseline, field)) else None
            for field in FIELDS
        },
    }
