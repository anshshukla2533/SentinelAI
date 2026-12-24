"""Rule-based risk scoring, trend forecasts, and report storage."""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .core import config
from .core.time import as_utc, utcnow
from .models import AnalysisReport, Incident, Machine
from .schemas import ServiceHealthCreate
from .thresholds import DEFAULTS, exceeds, Thresholds

def calculate_service_status(health: ServiceHealthCreate, limits: Thresholds = DEFAULTS):
    if not health.running:
        return "critical"

    if exceeds(health.process_cpu, limits.cpu_limit) or exceeds(health.process_memory, limits.memory_limit):
        return "warning"

    return "healthy"


def average(values):
    if not values:
        return None

    return round(sum(values) / len(values), 2)


def calculate_risk_level(score: int):
    if score >= 80:
        return "critical"

    if score >= 50:
        return "warning"

    return "healthy"


def metric_rate_per_hour(metrics, field_name):
    valid_metrics = [
        metric
        for metric in metrics
        if getattr(metric, field_name) is not None and metric.created_at is not None
    ]

    if len(valid_metrics) < 2:
        return None

    first_metric = valid_metrics[0]
    latest_metric = valid_metrics[-1]
    elapsed_seconds = (latest_metric.created_at - first_metric.created_at).total_seconds()

    if elapsed_seconds <= 0:
        return None

    return (getattr(latest_metric, field_name) - getattr(first_metric, field_name)) / (
        elapsed_seconds / 3600
    )


def format_duration(hours):
    if hours < 1:
        minutes = max(1, round(hours * 60))
        return f"{minutes} minute{'' if minutes == 1 else 's'}"

    if hours < 48:
        return f"{round(hours, 1)} hours"

    return f"{round(hours / 24, 1)} days"


def forecast_threshold_crossing(latest_metric, metrics, field_name, limit, label, max_hours):
    if limit >= 100 or max_hours <= 0:
        return None

    threshold = min(100, limit + 5)
    name = "CPU" if label == "cpu" else label.capitalize()
    if latest_metric is None or getattr(latest_metric, field_name) is None:
        return None

    rate = metric_rate_per_hour(metrics, field_name)

    if rate is None or rate <= 0:
        return None

    current_value = getattr(latest_metric, field_name)
    hours_until_threshold = (threshold - current_value) / rate

    if hours_until_threshold <= 0:
        return {
            "signal": label,
            "score": 25,
            "reason": f"{name} is already above the danger threshold at {current_value}%",
            "likely_failure_at": datetime.now(timezone.utc),
            "time_to_failure": "now",
        }

    if hours_until_threshold > max_hours:
        return None

    likely_failure_at = datetime.now(timezone.utc) + timedelta(hours=hours_until_threshold)
    score = 35 if hours_until_threshold <= 24 else 25 if hours_until_threshold <= 72 else 15

    return {
        "signal": label,
        "score": score,
        "reason": (
            f"{name} is rising {round(rate, 2)} percentage points/hour and may cross "
            f"{threshold}% in {format_duration(hours_until_threshold)}"
        ),
        "likely_failure_at": likely_failure_at,
        "time_to_failure": format_duration(hours_until_threshold),
    }


def build_prevention_steps(risk_level, predicted_failure):
    if risk_level == "healthy":
        return "Continue collecting telemetry; review trend reports after meaningful load changes."

    if predicted_failure == "disk saturation":
        return "Free disk space; rotate or compress logs; move high-growth data; increase volume size."

    if predicted_failure == "memory saturation":
        return "Inspect top memory processes; restart leaking services; raise memory limits or add capacity."

    if predicted_failure == "cpu saturation":
        return "Inspect high-CPU processes; reduce workload; scale the service; check recent deployments."

    return "Review recent error logs; inspect active incidents; prepare rollback or capacity mitigation."


def build_analysis_report(service_name, hostname, metrics, logs, open_incidents, limits: Thresholds = DEFAULTS, unusual: list[str] | None = None):
    latest_metric = metrics[-1] if metrics else None
    avg_cpu = average([metric.cpu for metric in metrics])
    avg_memory = average([metric.memory for metric in metrics])
    avg_disk = average([metric.disk for metric in metrics if metric.disk is not None])
    error_logs = [log for log in logs if log.level in {"error", "critical"}]

    score = 0
    reasons = []
    forecasts = [
        forecast_threshold_crossing(latest_metric, metrics, "disk", limits.disk_limit, "disk", limits.forecast_hours),
        forecast_threshold_crossing(latest_metric, metrics, "memory", limits.memory_limit, "memory", limits.forecast_hours),
        forecast_threshold_crossing(latest_metric, metrics, "cpu", limits.cpu_limit, "cpu", limits.forecast_hours),
    ]
    forecasts = [forecast for forecast in forecasts if forecast is not None]

    if latest_metric and exceeds(latest_metric.cpu, limits.cpu_limit):
        score += 35
        reasons.append(f"CPU is high at {latest_metric.cpu}% (limit {limits.cpu_limit}%)")
    elif limits.cpu_limit < 100 and avg_cpu is not None and avg_cpu >= limits.cpu_limit - 15:
        score += 20
        reasons.append(f"Average CPU is elevated at {avg_cpu}%")

    if latest_metric and exceeds(latest_metric.memory, limits.memory_limit):
        score += 30
        reasons.append(f"Memory is high at {latest_metric.memory}% (limit {limits.memory_limit}%)")
    elif limits.memory_limit < 100 and avg_memory is not None and avg_memory >= limits.memory_limit - 10:
        score += 20
        reasons.append(f"Average memory is elevated at {avg_memory}%")

    if latest_metric and exceeds(latest_metric.disk, limits.disk_limit):
        score += 25
        reasons.append(f"Disk usage is high at {latest_metric.disk}% (limit {limits.disk_limit}%)")
    elif limits.disk_limit < 100 and avg_disk is not None and avg_disk >= limits.disk_limit - 5:
        score += 15
        reasons.append(f"Average disk usage is elevated at {avg_disk}%")

    counted_errors = max(0, len(error_logs) - limits.ignored_errors)
    if counted_errors:
        score += min(30, counted_errors * 10)
        reasons.append(f"{len(error_logs)} error or critical logs were seen recently")

    if open_incidents:
        score += min(25, len(open_incidents) * 15)
        reasons.append(f"{len(open_incidents)} active incidents are already open")

    if unusual:
        # Whoever turned this on wants to know, so it is enough for a warning by itself.
        score += 50
        reasons.extend(unusual)

    for forecast in forecasts:
        score += forecast["score"]
        reasons.append(forecast["reason"])

    risk_score = min(score, 100)
    risk_level = calculate_risk_level(risk_score)
    strongest_forecast = (
        sorted(forecasts, key=lambda forecast: forecast["likely_failure_at"])[0]
        if forecasts
        else None
    )
    predicted_failure = None
    likely_failure_at = None
    time_to_failure = None

    if strongest_forecast:
        predicted_failure = f"{strongest_forecast['signal']} saturation"
        likely_failure_at = strongest_forecast["likely_failure_at"]
        time_to_failure = strongest_forecast["time_to_failure"]
    elif counted_errors:
        predicted_failure = "service instability"
    elif open_incidents:
        predicted_failure = "incident escalation"

    if not reasons:
        reasons.append("No strong risk signals found in the current window")

    if risk_level == "critical":
        recommendation = "Escalate now, inspect the service host, and review recent error logs."
    elif risk_level == "warning":
        recommendation = (
            "Watch closely, review recent logs, and prepare mitigation if resource usage keeps rising."
        )
    else:
        recommendation = "No immediate action required; continue monitoring."

    summary = f"{service_name} risk is {risk_level} ({risk_score}/100): " + "; ".join(reasons)
    prevention_steps = build_prevention_steps(risk_level, predicted_failure)

    return {
        "service_name": service_name,
        "hostname": hostname,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "summary": summary,
        "recommendation": recommendation,
        "predicted_failure": predicted_failure,
        "likely_failure_at": likely_failure_at,
        "time_to_failure": time_to_failure,
        "prevention_steps": prevention_steps,
    }


def save_report(db: Session, user_id: int, machine: Machine, analysis: dict, target: str | None) -> AnalysisReport:
    """Refresh the latest report while the result is unchanged; add a row when it means something new."""
    now = utcnow()
    latest = (
        db.query(AnalysisReport)
        .filter(
            AnalysisReport.machine_id == machine.id,
            AnalysisReport.service_name == analysis["service_name"],
        )
        .order_by(AnalysisReport.created_at.desc(), AnalysisReport.id.desc())
        .first()
    )
    if (
        latest is not None
        and latest.risk_level == analysis["risk_level"]
        and abs(latest.risk_score - analysis["risk_score"]) <= 5
        and now - as_utc(latest.created_at) < timedelta(minutes=config.REPORT_COOLDOWN_MINUTES)
    ):
        for field, value in analysis.items():
            setattr(latest, field, value)
        latest.last_evaluated_at = now
        return latest

    report = AnalysisReport(
        user_id=user_id,
        organization_id=machine.organization_id,
        machine_id=machine.id,
        **analysis,
        notification_target=target,
        notification_sent=0,
        last_evaluated_at=now,
    )
    db.add(report)
    db.flush()
    return report


def analysis_response(report: AnalysisReport, incident: Incident | None, metrics_count: int, logs_count: int):
    response = {
        "message": "Analysis report generated successfully",
        "report_id": report.id,
        "risk_level": report.risk_level,
        "risk_score": report.risk_score,
        "summary": report.summary,
        "recommendation": report.recommendation,
        "predicted_failure": report.predicted_failure,
        "likely_failure_at": report.likely_failure_at,
        "time_to_failure": report.time_to_failure,
        "prevention_steps": report.prevention_steps,
        "notification_sent": bool(report.notification_sent),
        "notification_error": report.notification_error,
        "metrics_count": metrics_count,
        "logs_count": logs_count,
    }
    if incident:
        response["incident_id"] = incident.id
    return response
