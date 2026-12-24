"""Ask web addresses and ports whether they answer, and open incidents when they do not."""

import http.client
import ipaddress
import logging
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import NamedTuple
from urllib.parse import urlsplit

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from .core import config
from .core.time import as_utc, utcnow
from .database import SessionLocal
from .incidents import auto_resolve, in_maintenance, raise_incident, worst_status
from .models import Machine, Service, UptimeCheck, UptimeResult

logger = logging.getLogger("sentinel.uptime")

# Slightly under a minute, because the background loop itself only looks every few seconds.
CHECK_INTERVAL = timedelta(seconds=55)
# One failure can be a network hiccup.
FAILURES_BEFORE_INCIDENT = 2
CERTIFICATE_WARNING = timedelta(days=14)
CONNECT_TIMEOUT_SECONDS = 5
TOTAL_TIMEOUT_SECONDS = 10
WORKERS = 20
DEFAULT_PORTS = {"http": 80, "https": 443}


class Probe(NamedTuple):
    ok: bool
    latency_ms: int | None = None
    status_code: int | None = None
    error: str | None = None
    tls_expires_at: datetime | None = None


def validate_check_url(url: str) -> None:
    """Raise ValueError with a readable message when an address cannot be checked."""
    if not url.isascii() or any(char.isspace() or ord(char) < 32 for char in url):
        raise ValueError("The address cannot contain spaces or special characters")
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise ValueError("Enter a valid address")
    if parts.scheme not in {"http", "https", "tcp"} or not host:
        raise ValueError("Start the address with https://, http://, or tcp://")
    if parts.username is not None or parts.password is not None:
        raise ValueError("The address cannot contain a username or password")
    if parts.scheme == "tcp" and (not port or parts.path or parts.query):
        raise ValueError("Write a port check as tcp://host:port")


def _resolve(host: str, port: int) -> list[str]:
    try:
        addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        raise ConnectionError("The host name could not be found")
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%")[0])
        # Link-local covers cloud metadata services, which must never be reachable from here.
        if ip.is_link_local or (not ip.is_global and not config.ALLOW_PRIVATE_CHECKS):
            raise ConnectionError("The host has a private address, which this server does not check")
    return addresses


def _connect(host: str, port: int) -> socket.socket:
    """Connect to an address that was just checked, so a changed DNS answer cannot redirect us."""
    error: OSError = ConnectionError("Could not connect")
    for address in _resolve(host, port)[:2]:
        try:
            return socket.create_connection((address, port), timeout=CONNECT_TIMEOUT_SECONDS)
        except OSError as failure:
            error = failure
    raise error


def _describe(error: Exception) -> str:
    if isinstance(error, ssl.SSLCertVerificationError):
        return f"Certificate problem: {error.verify_message}"
    if isinstance(error, TimeoutError):
        return "No answer in time"
    if isinstance(error, ConnectionRefusedError):
        return "Connection refused"
    if type(error) is ConnectionError:
        return str(error)
    return "Could not connect" if isinstance(error, OSError) else "The answer was not valid HTTP"


def probe(url: str) -> Probe:
    parts = urlsplit(url)
    port = parts.port or DEFAULT_PORTS.get(parts.scheme)
    connection = None
    expires_at = None
    timed_out = threading.Event()
    started = time.monotonic()

    def give_up():
        # Socket timeouts restart with every byte. This ends a server that answers very slowly.
        timed_out.set()
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    timer = None
    try:
        connection = _connect(parts.hostname, port)
        timer = threading.Timer(TOTAL_TIMEOUT_SECONDS, give_up)
        timer.daemon = True
        if parts.scheme == "https":
            context = ssl.create_default_context()
            connection = context.wrap_socket(
                connection, server_hostname=parts.hostname, do_handshake_on_connect=False
            )
        timer.start()
        if parts.scheme == "https":
            connection.do_handshake()
            expires = ssl.cert_time_to_seconds(connection.getpeercert()["notAfter"])
            expires_at = datetime.fromtimestamp(expires, timezone.utc)
        if parts.scheme == "tcp":
            return Probe(True, round((time.monotonic() - started) * 1000))

        client = http.client.HTTPConnection(parts.hostname, port)
        client.sock = connection
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        headers = {"Host": parts.netloc, "User-Agent": "SentinelAI", "Accept": "*/*", "Connection": "close"}
        client.request("GET", target, headers=headers)
        # Redirects are not followed: they could lead to an address that was never checked.
        status = client.getresponse().status
        # On Linux, giving up looks like a normal end of the headers instead of an error.
        if timed_out.is_set():
            raise TimeoutError
        latency = round((time.monotonic() - started) * 1000)
        if status >= 400:
            return Probe(False, latency, status, f"Answered with HTTP {status}", expires_at)
        return Probe(True, latency, status, None, expires_at)
    except (OSError, http.client.HTTPException, ValueError) as error:
        message = "No answer in time" if timed_out.is_set() else _describe(error)
        return Probe(False, error=message[:255], tls_expires_at=expires_at)
    finally:
        if timer is not None:
            timer.cancel()
        if connection is not None:
            connection.close()


def set_service_status(db: Session, service: Service, status: str) -> None:
    """The last-seen column changes on every write, but only the agent is a sign of life."""
    db.execute(
        update(Service)
        .where(Service.id == service.id)
        .values(status=status, last_seen_at=Service.last_seen_at)
        .execution_options(synchronize_session=False)
    )


def _save(check_id: int, url: str, result: Probe) -> None:
    with SessionLocal() as db:
        check = db.get(UptimeCheck, check_id)
        if check is None or check.url != url:
            return
        service = db.get(Service, check.service_id)
        now = utcnow()
        db.add(
            UptimeResult(
                organization_id=check.organization_id,
                check_id=check.id,
                ok=result.ok,
                latency_ms=result.latency_ms,
                status_code=result.status_code,
                error=result.error,
                created_at=now,
            )
        )
        check.failures = 0 if result.ok else check.failures + 1
        if result.tls_expires_at is not None:
            check.tls_expires_at = result.tls_expires_at

        changes = []
        same = {"machine_id": service.machine_id, "service_id": service.id}
        opening = {
            **same,
            "user_id": check.created_by_user_id,
            "organization_id": check.organization_id,
            "service_name": service.name,
        }
        if result.ok:
            changes += auto_resolve(db, **same, source="uptime", message="The address answers again.")
        elif check.failures >= FAILURES_BEFORE_INCIDENT:
            changes.append(
                raise_incident(
                    db,
                    **opening,
                    source="uptime",
                    severity="critical",
                    title=f"{service.name} does not answer",
                    message=f"{result.error}.",
                )
            )
        if result.tls_expires_at is not None:
            if result.tls_expires_at - now < CERTIFICATE_WARNING:
                changes.append(
                    raise_incident(
                        db,
                        **opening,
                        source="certificate",
                        severity="warning",
                        title=f"The certificate of {service.name} expires soon",
                        message=f"It ends on {result.tls_expires_at:%Y-%m-%d %H:%M} UTC.",
                    )
                )
            else:
                changes += auto_resolve(db, **same, source="certificate", message="The certificate was renewed.")
        if any(changes):
            set_service_status(db, service, worst_status(db, service, "healthy"))
        db.commit()


def run_uptime_checks() -> int:
    """Check every address that is due. Safe to run in several workers."""
    now = utcnow()
    claimed = []
    with SessionLocal() as db:
        due = or_(UptimeCheck.last_checked_at.is_(None), UptimeCheck.last_checked_at <= now - CHECK_INTERVAL)
        rows = (
            db.query(UptimeCheck, Service)
            .join(Service, Service.id == UptimeCheck.service_id)
            .join(Machine, Machine.id == Service.machine_id)
            .filter(due, Machine.status != "revoked")
            .all()
        )
        for check, service in rows:
            # Planned downtime does not count against the uptime.
            if in_maintenance(db, service.machine_id, service.name):
                continue
            won = db.execute(
                update(UptimeCheck)
                .where(UptimeCheck.id == check.id, due)
                .values(last_checked_at=now)
                .execution_options(synchronize_session=False)
            ).rowcount
            if won:
                claimed.append((check.id, check.url))
        db.commit()

    def check_one(item):
        check_id, url = item
        try:
            _save(check_id, url, probe(url))
        except Exception:
            logger.exception("Uptime check failed check_id=%s", check_id)

    if claimed:
        with ThreadPoolExecutor(min(WORKERS, len(claimed))) as pool:
            list(pool.map(check_one, claimed))
    return len(claimed)


def uptime_percent(results: list) -> float | None:
    """Rounded down, so that 100 always means that nothing failed."""
    if not results:
        return None
    return sum(1 for item in results if item.ok) * 10000 // len(results) / 100


def results_since(db: Session, check_id: int, age: timedelta) -> list:
    return (
        db.query(UptimeResult.created_at, UptimeResult.ok, UptimeResult.latency_ms, UptimeResult.error)
        .filter(UptimeResult.check_id == check_id, UptimeResult.created_at >= utcnow() - age)
        .order_by(UptimeResult.id)
        .all()
    )


def summarize(db: Session, check: UptimeCheck) -> dict:
    week = results_since(db, check.id, timedelta(days=7))
    yesterday = utcnow() - timedelta(days=1)
    day = [item for item in week if as_utc(item.created_at) >= yesterday]
    last = week[-1] if week else None

    buckets: dict[int, list[int]] = {}
    for item in day:
        if item.ok and item.latency_ms is not None:
            slot = int(as_utc(item.created_at).timestamp()) // 900 * 900
            buckets.setdefault(slot, []).append(item.latency_ms)
    return {
        "url": check.url,
        "last_checked_at": as_utc(check.last_checked_at),
        "ok": last.ok if last else None,
        "latency_ms": last.latency_ms if last else None,
        "error": last.error if last else None,
        "tls_expires_at": as_utc(check.tls_expires_at),
        "uptime_24h": uptime_percent(day),
        "uptime_7d": uptime_percent(week),
        "points": [
            {"time": datetime.fromtimestamp(slot, timezone.utc), "latency_ms": round(sum(items) / len(items))}
            for slot, items in sorted(buckets.items())
        ],
        "failures": [
            {"time": as_utc(item.created_at), "error": item.error} for item in reversed(week) if not item.ok
        ][:5],
    }
