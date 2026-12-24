"""Time-bucketed metric history. Aggregation happens in SQL so long ranges stay cheap."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import Integer, cast, func
from sqlalchemy.orm import Session

from .core.time import as_utc, utcnow
from .models import Metric

# range name -> (total seconds, bucket seconds)
RANGES = {
    "15m": (900, 30),
    "1h": (3600, 60),
    "6h": (21600, 300),
    "24h": (86400, 900),
    "7d": (604800, 7200),
}


def _bucket(db: Session, seconds: int):
    if db.get_bind().dialect.name == "sqlite":
        epoch = cast(func.strftime("%s", Metric.created_at), Integer)
        return epoch - epoch % seconds
    epoch = cast(func.floor(func.extract("epoch", Metric.created_at)), Integer)
    return epoch - epoch % seconds


def _window(total: int, bucket: int) -> tuple[int, int]:
    end = int(utcnow().timestamp()) // bucket * bucket
    return end - total + bucket, end


def _iso(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def metric_history(db: Session, filters: list, range_name: str) -> dict:
    total, seconds = RANGES[range_name]
    start, end = _window(total, seconds)
    bucket = _bucket(db, seconds).label("bucket")
    rows = (
        db.query(
            bucket,
            Metric.machine_id,
            Metric.service_name,
            func.count(Metric.id),
            func.sum(Metric.cpu),
            func.max(Metric.cpu),
            func.sum(Metric.memory),
            func.max(Metric.memory),
            func.count(Metric.disk),
            func.sum(Metric.disk),
            func.max(Metric.disk),
            func.max(Metric.network_recv),
            func.max(Metric.network_sent),
            func.max(Metric.created_at),
        )
        .filter(
            *filters,
            # One extra bucket gives the first network rate something to compare with.
            Metric.created_at >= datetime.fromtimestamp(start - seconds, timezone.utc),
        )
        .group_by(bucket, Metric.machine_id, Metric.service_name)
        .order_by(bucket)
        .all()
    )

    grouped = defaultdict(list)
    network = defaultdict(lambda: [None, None])
    previous: dict = {}
    for row in rows:
        epoch, machine_id, service_name = int(row[0]), row[1], row[2]
        # Counters are cumulative since boot, so traffic is the increase between samples.
        series = (machine_id, service_name)
        if series in previous and epoch >= start:
            last_time, last_counters = previous[series]
            # Use the real time between samples: buckets hold uneven numbers of them.
            elapsed = (as_utc(row[13]) - last_time).total_seconds()
            for index, (now_value, last_value) in enumerate(zip(row[11:13], last_counters)):
                if now_value is None or last_value is None or now_value < last_value or elapsed <= 0:
                    continue
                rate = (now_value - last_value) / elapsed
                network[epoch][index] = (network[epoch][index] or 0) + rate
        previous[series] = (as_utc(row[13]), row[11:13])
        if epoch >= start:
            grouped[epoch].append(row)

    points = []
    for epoch, items in sorted(grouped.items()):
        samples = sum(item[3] for item in items)
        disk_samples = sum(item[8] for item in items)
        disk_max = [item[10] for item in items if item[10] is not None]
        points.append(
            {
                "time": _iso(epoch),
                "samples": samples,
                "cpu_avg": round(sum(item[4] for item in items) / samples, 1),
                "cpu_max": max(item[5] for item in items),
                "memory_avg": round(sum(item[6] for item in items) / samples, 1),
                "memory_max": max(item[7] for item in items),
                "disk_avg": round(sum(item[9] or 0 for item in items) / disk_samples, 1) if disk_samples else None,
                "disk_max": max(disk_max) if disk_max else None,
                "network_in": network[epoch][0],
                "network_out": network[epoch][1],
            }
        )
    return {
        "range": range_name,
        "bucket_seconds": seconds,
        "start": _iso(start),
        "end": _iso(end),
        "points": points,
    }


def machine_activity(db: Session, filters: list) -> dict:
    """Last hour in one-minute slots per machine: peak CPU/memory, or null when nothing arrived."""
    total, seconds = RANGES["1h"]
    start, _ = _window(total, seconds)
    slots = total // seconds
    bucket = _bucket(db, seconds).label("bucket")
    rows = (
        db.query(Metric.machine_id, bucket, func.max(Metric.cpu), func.max(Metric.memory))
        .filter(*filters, Metric.created_at >= utcnow() - timedelta(seconds=total + seconds))
        .group_by(Metric.machine_id, bucket)
        .all()
    )
    machines: dict = {}
    for machine_id, epoch, cpu, memory in rows:
        index = (int(epoch) - start) // seconds
        if 0 <= index < slots:
            machines.setdefault(str(machine_id), [None] * slots)[index] = max(cpu, memory)
    return {"start": _iso(start), "bucket_seconds": seconds, "machines": machines}
