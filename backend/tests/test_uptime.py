import socket
import ssl
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app import uptime
from app.core import config
from app.core.time import utcnow
from app.database import SessionLocal
from app.models import UptimeCheck, UptimeResult


@contextmanager
def web_server(status=200, context=None):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers["Host"]))
            self.send_response(server.status)
            self.send_header("Location", "http://127.0.0.1:1/elsewhere")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.status, server.seen = status, seen
    if context:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def certificate(tmp_path):
    def _make(days):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
        now = datetime.now(timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=30))
            .not_valid_after(now + timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256())
        )
        path = tmp_path / f"cert{days}.pem"
        path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
            + cert.public_bytes(serialization.Encoding.PEM)
        )
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        return path, context

    return _make


@pytest.fixture
def watched(client, user_factory, machine_factory):
    """A service with an uptime check, and helpers to run it."""
    owner = user_factory()
    agent = machine_factory(owner, activate=True)
    health = {"service_name": "api", "running": True}
    service_id = client.post("/services/health", json=health, headers=agent["headers"]).json()["service_id"]
    path = f"/services/{service_id}/uptime"

    class Watched:
        def watch(self, url):
            response = client.put(path, json={"url": url}, headers=owner["headers"])
            assert response.status_code == 200, response.text

        def run(self, times=1):
            for _ in range(times):
                with SessionLocal() as db:
                    db.query(UptimeCheck).filter(UptimeCheck.service_id == service_id).update({"last_checked_at": None})
                    db.commit()
                uptime.run_uptime_checks()

        def read(self):
            return client.get(path, headers=owner["headers"]).json()["check"]

        def incidents(self):
            found = client.get("/incidents", headers=owner["headers"]).json()
            return [(item["source"], item["severity"], item["status"]) for item in found]

        def status(self):
            return client.get(f"/services/{service_id}", headers=owner["headers"]).json()["status"]

    item = Watched()
    item.owner, item.agent, item.path, item.service_id = owner, agent, path, service_id
    return item


def test_probe_reads_real_answers():
    with web_server() as server:
        port = server.server_port
        good = uptime.probe(f"http://127.0.0.1:{port}/health?deep=1")
        assert good.ok and good.status_code == 200 and good.latency_ms is not None
        assert server.seen == [("/health?deep=1", f"127.0.0.1:{port}")]
        assert uptime.probe(f"tcp://127.0.0.1:{port}").ok
        # Redirects count as an answer, but are not followed.
        server.status = 302
        assert uptime.probe(f"http://127.0.0.1:{port}").status_code == 302
        server.status = 503
        bad = uptime.probe(f"http://127.0.0.1:{port}")
        assert (bad.ok, bad.error) == (False, "Answered with HTTP 503")
    assert not uptime.probe(f"tcp://127.0.0.1:{free_port()}").ok
    assert uptime.probe("http://does-not-exist.invalid").error == "The host name could not be found"


def test_probe_gives_up_on_servers_that_never_finish(monkeypatch):
    monkeypatch.setattr(uptime, "TOTAL_TIMEOUT_SECONDS", 1)
    listener = socket.create_server(("127.0.0.1", 0))

    def drip():
        connection, _ = listener.accept()
        try:
            connection.sendall(b"HTTP/1.1 200 OK\r\n")
            for number in range(100):
                connection.sendall(f"X-{number}: 1\r\n".encode())
                time.sleep(0.1)
        except OSError:
            pass

    threading.Thread(target=drip, daemon=True).start()
    started = time.monotonic()
    result = uptime.probe(f"http://127.0.0.1:{listener.getsockname()[1]}")
    listener.close()
    assert (result.ok, result.error) == (False, "No answer in time")
    assert time.monotonic() - started < 4


def test_private_addresses_are_refused_on_shared_servers(monkeypatch):
    # Cloud metadata services are never allowed.
    assert "private address" in uptime.probe("http://169.254.169.254/latest").error
    monkeypatch.setattr(config, "ALLOW_PRIVATE_CHECKS", False)
    with web_server() as server:
        for host in ("127.0.0.1", "localhost", "[::ffff:127.0.0.1]"):
            assert "private address" in uptime.probe(f"http://{host}:{server.server_port}").error, host
        assert server.seen == []


def test_invalid_addresses_are_rejected(client, watched):
    for url in ("ftp://a.com", "a.com", "https://", "https://u:p@a.com", "tcp://a.com", "tcp://a.com:80/x",
                "http://a.com:99999", "http://a.com/a b", "http://a.com/\r\nX: 1", "http://ä.com"):
        response = client.put(watched.path, json={"url": url}, headers=watched.owner["headers"])
        assert response.status_code == 422, url


def test_outage_opens_one_incident_and_closes_it(client, watched):
    with web_server(status=500) as server:
        watched.watch(f"http://127.0.0.1:{server.server_port}")
        assert watched.read()["ok"] is None
        watched.run()
        assert watched.incidents() == []  # a single failure can be a hiccup
        watched.run(2)
        assert watched.incidents() == [("uptime", "critical", "open")]
        assert watched.status() == "critical"
        # The agent still sees a running process. That must not hide the outage.
        client.post("/services/health", json={"service_name": "api", "running": True}, headers=watched.agent["headers"])
        assert watched.status() == "critical"
        server.status = 200
        watched.run()
    assert watched.incidents() == [("uptime", "critical", "resolved")]
    assert watched.status() == "healthy"
    check = watched.read()
    assert (check["ok"], check["uptime_24h"], check["uptime_7d"]) == (True, 25.0, 25.0)
    assert len(check["points"]) == 1 and len(check["failures"]) == 3
    # Not due again yet.
    assert uptime.run_uptime_checks() == 0


def test_maintenance_pauses_checks(client, watched):
    watched.watch(f"tcp://127.0.0.1:{free_port()}")
    window = {
        "machine_id": watched.agent["machine"]["id"],
        "reason": "upgrade",
        "ends_at": (utcnow() + timedelta(hours=1)).isoformat(),
    }
    assert client.post("/maintenance-windows", json=window, headers=watched.owner["headers"]).status_code == 201
    watched.run(3)
    assert watched.incidents() == [] and watched.read()["uptime_24h"] is None


def test_certificates(watched, certificate, monkeypatch):
    path, context = certificate(5)
    with web_server(context=context) as server:
        url = f"https://localhost:{server.server_port}"
        # Nobody signed this certificate, so browsers would refuse it too.
        assert uptime.probe(url).error.startswith("Certificate problem")

        create = ssl.create_default_context
        monkeypatch.setattr(uptime.ssl, "create_default_context", lambda: create(cafile=str(path)))
        watched.watch(url)
        watched.run(2)
        assert watched.incidents() == [("certificate", "warning", "open")]
        assert watched.read()["ok"] is True
    path, context = certificate(90)
    with web_server(context=context) as server:
        monkeypatch.setattr(uptime, "probe", lambda _: probed)
        probed = uptime.Probe(True, 5, 200, None, utcnow() + timedelta(days=90))
        watched.run()
    assert watched.incidents() == [("certificate", "warning", "resolved")]


def test_removing_or_changing_a_check(client, watched, user_factory):
    watched.watch(f"tcp://127.0.0.1:{free_port()}")
    watched.run(2)
    assert watched.incidents() == [("uptime", "critical", "open")]
    stranger = user_factory()
    assert client.get(watched.path, headers=stranger["headers"]).status_code == 404
    assert client.delete(watched.path, headers=stranger["headers"]).status_code == 404
    watched.watch("tcp://127.0.0.1:1")
    assert watched.read()["uptime_7d"] is None  # old results belong to the old address
    # A result that arrives after the address changed is dropped.
    with SessionLocal() as db:
        check_id = db.query(UptimeCheck.id).filter(UptimeCheck.service_id == watched.service_id).scalar()
    uptime._save(check_id, "tcp://old:1", uptime.Probe(True))
    assert watched.read()["ok"] is None
    assert client.delete(watched.path, headers=watched.owner["headers"]).status_code == 204
    assert watched.incidents() == [("uptime", "critical", "resolved")]
    assert watched.read() is None
    with SessionLocal() as db:
        assert db.query(UptimeResult).filter(UptimeResult.check_id == check_id).count() == 0


def test_uptime_is_never_rounded_up_to_100():
    results = [uptime.Probe(True)] * 100000 + [uptime.Probe(False)]
    assert uptime.uptime_percent(results) == 99.99
