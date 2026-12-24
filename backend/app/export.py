"""An incident as a Markdown document: what happened, the evidence, and room for the lessons."""

import re
from datetime import datetime

from .core.time import as_utc, utcnow
from .models import AnalysisReport, Incident, IncidentEvent, LogEntry, Metric
from .runbooks import steps_of

LISTED_LOGS = 50


def _time(value: datetime | None) -> str:
    return f"{as_utc(value):%Y-%m-%d %H:%M:%S} UTC" if value else "-"


def _inline(text: str | None) -> str:
    """Keep outside text on one line and stop it from being read as Markdown or HTML."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join((text or "").split()))


def _block(text: str) -> list[str]:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return [f"{fence}text", text, fence]


def _duration(start: datetime, end: datetime) -> str:
    minutes = int((as_utc(end) - as_utc(start)).total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def incident_markdown(
    incident: Incident,
    machine_name: str,
    assignee: str | None,
    events: list[IncidentEvent],
    metrics: list[Metric],
    logs: list[LogEntry],
    logs_count: int,
    report: AnalysisReport | None,
    runbook: str | None,
) -> str:
    """Logs arrive newest first; everything else is in time order."""
    end = incident.resolved_at or utcnow()
    lines = [
        f"# Incident {incident.id}: {_inline(incident.title)}",
        "",
        f"- **Severity:** {incident.severity}",
        f"- **Status:** {incident.status}",
        f"- **Service:** {_inline(incident.service_name)} on {_inline(machine_name)}",
        f"- **Opened:** {_time(incident.created_at)}",
        f"- **Resolved:** {_time(incident.resolved_at) if incident.resolved_at else 'not yet'}",
        f"- **Duration:** {_duration(incident.created_at, end)}{'' if incident.resolved_at else ' so far'}",
        f"- **Assigned to:** {_inline(assignee) if assignee else 'nobody'}",
        "",
        "## Timeline",
        "",
    ]
    lines += [
        f"- {_time(event.created_at)}: {_inline(event.message)}{f' ({_inline(event.actor)})' if event.actor else ''}"
        for event in events
    ] or ["Nothing was recorded."]

    steps = steps_of(runbook)
    if steps:
        done = set(incident.done_steps or [])
        lines += ["", "## Runbook steps", ""] + [f"- [{'x' if step in done else ' '}] {_inline(step)}" for step in steps]

    if report:
        lines += [
            "",
            f"## Risk report: {report.risk_score} of 100",
            "",
            _inline(report.summary),
            "",
            f"Advice: {_inline(report.recommendation)}",
        ]

    if metrics:
        lines += ["", "## Metrics", "", "| | Lowest | Average | Highest |", "|---|---|---|---|"]
        for label, field in (("CPU", "cpu"), ("Memory", "memory"), ("Disk", "disk")):
            values = [value for value in (getattr(item, field) for item in metrics) if value is not None]
            if values:
                lines.append(f"| {label} | {min(values):.1f}% | {sum(values) / len(values):.1f}% | {max(values):.1f}% |")

    if logs:
        shown = logs[:LISTED_LOGS]
        lines += ["", "## Logs", "", f"The latest {len(shown)} of {logs_count}.", ""]
        lines += _block(
            "\n".join(f"{_time(item.created_at)} {item.level.upper()} {' '.join(item.message.split())}" for item in reversed(shown))
        )

    lines += ["", "## Cause", "", "", "## What we change", "", "- [ ] ", ""]
    return "\n".join(lines)
