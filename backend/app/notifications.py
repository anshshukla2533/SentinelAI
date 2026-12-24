"""Notification outbox: queue rows with the incident change, then deliver with retries."""

import ipaddress
import json
import logging
import smtplib
import socket
import urllib.error
import urllib.request
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlencode, urlsplit
from uuid import uuid4

from sqlalchemy import delete, or_, update
from sqlalchemy.orm import Session

from .core import config
from .core.time import utcnow
from .database import SessionLocal
from .models import (
    AnalysisReport,
    Incident,
    IncidentEvent,
    NotificationChannel,
    NotificationEvent,
    PushSubscription,
)
from .runbooks import runbook_for
from .webpush import encrypt, headers_for

logger = logging.getLogger("sentinel.notifications")

CHANNEL_TYPES = {"email", "webhook", "slack", "discord"}
EVENT_TYPES = ("opened", "escalated", "acknowledged", "resolved")
PUSH_EVENTS = {"opened", "escalated", "resolved"}
SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}
MAX_ATTEMPTS = 5
LEASE_SECONDS = 120
RUNBOOK_LENGTH = 1000
SEND_TIMEOUT_SECONDS = 10


class DeliveryError(Exception):
    def __init__(self, message: str, retry: bool = True, status: int | None = None):
        super().__init__(message)
        self.retry = retry
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def validate_webhook_url(channel_type: str, url: str) -> None:
    """Raise ValueError with a readable message when a webhook URL cannot be used."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        parts.port
    except ValueError:
        raise ValueError("Enter a valid webhook URL")
    if parts.scheme not in {"http", "https"} or not host:
        raise ValueError("Webhook URL must start with https://")
    if parts.username or parts.password:
        raise ValueError("Webhook URL cannot contain a username or password")
    if channel_type == "slack" and (host != "hooks.slack.com" or parts.scheme != "https"):
        raise ValueError("Slack webhook URLs start with https://hooks.slack.com/")
    if channel_type == "discord" and (
        host not in {"discord.com", "discordapp.com"}
        or parts.scheme != "https"
        or not parts.path.startswith("/api/webhooks/")
    ):
        raise ValueError("Discord webhook URLs start with https://discord.com/api/webhooks/")
    if parts.scheme == "http" and not config.ALLOW_PRIVATE_WEBHOOKS:
        raise ValueError("Webhook URL must use https")


def _reject_private_host(url: str) -> None:
    if config.ALLOW_PRIVATE_WEBHOOKS:
        return
    parts = urlsplit(url)
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(parts.hostname, parts.port or 443)}
    except OSError:
        raise DeliveryError("Webhook host could not be resolved")
    if any(not ipaddress.ip_address(address.split("%")[0]).is_global for address in addresses):
        raise DeliveryError("Webhook host resolves to a private address", retry=False)


def _post(url: str, data: bytes, headers: dict) -> None:
    _reject_private_host(url)
    request = urllib.request.Request(url, data=data, headers={**headers, "User-Agent": "SentinelAI"}, method="POST")
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=SEND_TIMEOUT_SECONDS):
            return
    except urllib.error.HTTPError as error:
        # 4xx will not fix itself, except for timeouts and rate limits.
        retry = error.code >= 500 or error.code in {408, 429}
        raise DeliveryError(f"Webhook returned HTTP {error.code}", retry=retry, status=error.code)
    except (OSError, ValueError):
        raise DeliveryError("Webhook could not be reached")


def _post_json(url: str, body: dict) -> None:
    _post(url, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})


def _send_push(device: dict, payload: dict) -> None:
    if not config.VAPID_PRIVATE_KEY:
        raise DeliveryError("Push alerts are not set up on this server", retry=False)
    message = {
        "title": payload["title"][:200],
        "body": payload["message"][:300],
        "url": payload.get("url", "/dashboard"),
        "tag": payload.get("tag"),
    }
    data = encrypt(json.dumps(message).encode("utf-8"), device["p256dh"], device["auth"])
    _post(device["endpoint"], data, headers_for(device["endpoint"], config.VAPID_PRIVATE_KEY, config.VAPID_CONTACT))


def send_email(target: str, subject: str, body: str) -> None:
    smtp = config.get_smtp_settings()
    if smtp is None:
        raise DeliveryError("SMTP is not configured", retry=False)
    if not (1 <= smtp["port"] <= 65535) or smtp["timeout"] <= 0:
        raise DeliveryError("SMTP is not configured correctly", retry=False)

    message = EmailMessage()
    message["Subject"] = " ".join(f"[SentinelAI] {subject}".split())
    message["From"] = smtp["from"]
    message["To"] = target
    message.set_content(body)
    try:
        with smtplib.SMTP(smtp["host"], smtp["port"], timeout=smtp["timeout"]) as client:
            if smtp["use_tls"]:
                client.starttls()
            if smtp["user"] and smtp["password"]:
                client.login(smtp["user"], smtp["password"])
            client.send_message(message)
    except Exception as error:
        raise DeliveryError(f"Email failed: {error}")


def format_text(payload: dict) -> str:
    lines = [payload["title"], payload["message"]]
    if payload.get("service"):
        lines.append(f"Service: {payload['service']}")
    if payload.get("severity"):
        lines.append(f"Severity: {payload['severity']}")
    if payload.get("runbook"):
        lines += ["", "Runbook:", payload["runbook"]]
    return "\n".join(lines)


def _send(channel_type: str, destination: str, payload: dict) -> None:
    if channel_type == "email":
        send_email(destination, payload["title"], format_text(payload))
    elif channel_type == "slack":
        text = format_text(payload).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        _post_json(destination, {"text": text})
    elif channel_type == "discord":
        _post_json(destination, {"content": format_text(payload)[:1900], "allowed_mentions": {"parse": []}})
    else:
        _post_json(destination, payload)


def _add(db: Session, key: str, payload: dict, event_type: str, organization_id: str, **fields) -> None:
    db.add(
        NotificationEvent(
            organization_id=organization_id,
            event_type=event_type,
            idempotency_key=key,
            payload=json.dumps(payload),
            state="pending",
            attempts=0,
            next_attempt_at=utcnow(),
            **fields,
        )
    )


def enqueue_incident(
    db: Session,
    incident: Incident,
    event: IncidentEvent,
    event_type: str,
    email_target: str | None = None,
    report_id: int | None = None,
) -> None:
    """Queue one delivery per matching channel. The caller commits."""
    if not config.NOTIFICATIONS_ENABLED:
        return
    prefix = {"opened": "", "escalated": "Escalated: ", "acknowledged": "Acknowledged: ", "resolved": "Resolved: "}
    payload = {
        "event": f"incident.{event_type}",
        "title": f"{prefix[event_type]}{incident.title}",
        "message": event.message,
        "incident_id": incident.id,
        "machine_id": str(incident.machine_id),
        "service": incident.service_name,
        "severity": incident.severity,
        "status": incident.status,
        "occurred_at": event.created_at.isoformat(),
    }
    if event_type in {"opened", "escalated"} and (runbook := runbook_for(db, incident)):
        payload["runbook"] = runbook[:RUNBOOK_LENGTH]
    channels = (
        db.query(NotificationChannel)
        .filter(
            NotificationChannel.organization_id == incident.organization_id,
            NotificationChannel.enabled.is_(True),
        )
        .all()
    )
    rank = SEVERITY_RANK.get(incident.severity, 1)
    for channel in channels:
        if event_type not in channel.events.split(",") or rank < SEVERITY_RANK[channel.min_severity]:
            continue
        _add(
            db,
            f"event-{event.id}-channel-{channel.id}",
            payload,
            event_type,
            incident.organization_id,
            channel_id=channel.id,
            incident_id=incident.id,
        )
    if event_type in PUSH_EVENTS and config.VAPID_PRIVATE_KEY:
        query = urlencode({"id": incident.id, "workspace": incident.organization_id})
        link = {"url": f"/dashboard/alerts?{query}", "tag": f"incident-{incident.id}"}
        devices = db.query(PushSubscription).filter(PushSubscription.organization_id == incident.organization_id)
        for device in devices:
            if rank >= SEVERITY_RANK[device.min_severity]:
                _add(
                    db,
                    f"event-{event.id}-push-{device.id}",
                    {**payload, **link},
                    event_type,
                    incident.organization_id,
                    push_subscription_id=device.id,
                    incident_id=incident.id,
                )
    if email_target:
        _add(
            db,
            f"event-{event.id}-agent-email",
            payload,
            event_type,
            incident.organization_id,
            email_target=email_target,
            incident_id=incident.id,
            report_id=report_id,
        )


def enqueue_digest(db: Session, channel: NotificationChannel, title: str, message: str) -> None:
    payload = {"event": "digest", "title": title, "message": message}
    _add(db, f"digest-{uuid4().hex}", payload, "digest", channel.organization_id, channel_id=channel.id)


def enqueue_test(db: Session, channel: NotificationChannel) -> str:
    key = f"test-{uuid4().hex}"
    payload = {
        "event": "test",
        "title": "SentinelAI test notification",
        "message": f"{channel.name} is connected.",
    }
    _add(db, key, payload, "test", channel.organization_id, channel_id=channel.id)
    return key


def enqueue_push_test(db: Session, device: PushSubscription) -> str:
    key = f"test-{uuid4().hex}"
    payload = {"event": "test", "title": "SentinelAI test alert", "message": f"{device.label} gets alerts."}
    _add(db, key, payload, "test", device.organization_id, push_subscription_id=device.id)
    return key


def _deliver_one(db: Session, event: NotificationEvent) -> bool:
    try:
        if event.push_subscription_id is not None:
            device = db.get(PushSubscription, event.push_subscription_id)
            if device is None:
                raise DeliveryError("Device was removed", retry=False)
            channel_type = "push"
            destination = {"endpoint": device.endpoint, "p256dh": device.p256dh, "auth": device.auth}
        elif event.channel_id is not None:
            channel = db.get(NotificationChannel, event.channel_id)
            if channel is None:
                raise DeliveryError("Channel was deleted", retry=False)
            if not channel.enabled and event.event_type != "test":
                raise DeliveryError("Channel is turned off", retry=False)
            channel_type, destination = channel.type, channel.destination
        else:
            channel_type, destination = "email", event.email_target
        payload = json.loads(event.payload)
        # Do not hold a database transaction open during network calls.
        db.commit()
        if channel_type == "push":
            _send_push(destination, payload)
        else:
            _send(channel_type, destination, payload)
        event.state, event.error, event.sent_at = "sent", None, utcnow()
    except DeliveryError as error:
        event.error = str(error)[:500]
        if event.push_subscription_id is not None:
            event.error = event.error.replace("Webhook", "Push service")
            if error.status in {404, 410}:
                # The person blocked alerts or removed the app in their browser.
                event.error = "This device no longer accepts alerts, so it was removed"
                db.execute(delete(PushSubscription).where(PushSubscription.id == event.push_subscription_id))
        # Test messages report their result immediately instead of retrying later.
        if error.retry and event.attempts < MAX_ATTEMPTS and event.event_type != "test":
            event.state = "pending"
            event.next_attempt_at = utcnow() + timedelta(seconds=30 * 2 ** (event.attempts - 1))
        else:
            event.state = "failed"

    if event.report_id is not None:
        report = db.get(AnalysisReport, event.report_id)
        if report is not None:
            report.notification_sent = 1 if event.state == "sent" else 0
            report.notification_error = event.error
    db.commit()
    return event.state == "sent"


def deliver_pending(limit: int = 50, key: str | None = None) -> int:
    """Send due rows. The claim is atomic, so several workers can run this safely."""
    db = SessionLocal()
    sent = 0
    try:
        now = utcnow()
        # Rows left in "sending" by a crashed worker become due again when the lease ends.
        due = db.query(NotificationEvent.id, NotificationEvent.attempts).filter(
            NotificationEvent.state.in_(["pending", "sending"]),
            NotificationEvent.next_attempt_at <= now,
        )
        if key:
            due = due.filter(NotificationEvent.idempotency_key == key)
        for event_id, attempts in due.order_by(NotificationEvent.id).limit(limit).all():
            claimed = db.execute(
                update(NotificationEvent)
                .where(
                    NotificationEvent.id == event_id,
                    NotificationEvent.attempts == attempts,
                    or_(NotificationEvent.state == "pending", NotificationEvent.state == "sending"),
                )
                .values(
                    state="sending",
                    attempts=attempts + 1,
                    next_attempt_at=utcnow() + timedelta(seconds=LEASE_SECONDS),
                )
                .execution_options(synchronize_session=False)
            ).rowcount
            db.commit()
            if not claimed:
                continue
            event = db.get(NotificationEvent, event_id, populate_existing=True)
            try:
                sent += _deliver_one(db, event)
            except Exception:
                db.rollback()
                logger.exception("Notification delivery failed event_id=%s", event_id)
        return sent
    finally:
        db.close()
