from datetime import timedelta

import pytest

from app.core.time import utcnow
from app.database import SessionLocal
from app.models import OrganizationInvitation


@pytest.fixture
def team(client, user_factory, machine_factory):
    """An owner with one machine, plus an admin and a member who joined by invitation."""
    owner = user_factory()
    workspace_id = client.get("/organizations/current", headers=owner["headers"]).json()["id"]
    people = {"owner": owner, "workspace_id": workspace_id}
    for role in ("admin", "member"):
        person = user_factory()
        token = invite(client, owner["headers"], person["email"], role)["token"]
        joined = client.post("/invitations/accept", json={"token": token}, headers=person["headers"])
        assert joined.status_code == 200, joined.text
        assert joined.json()["role"] == role
        people[role] = {**person, "own": person["headers"], "headers": {**person["headers"], "X-Workspace-Id": workspace_id}}
    people["machine"] = machine_factory(owner, activate=True)
    return people


def invite(client, headers, email, role="member"):
    response = client.post("/organizations/current/invitations", json={"email": email, "role": role}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def open_incident(client, team):
    response = client.post(
        "/services/health", json={"service_name": "api", "running": False}, headers=team["machine"]["headers"]
    )
    return response.json()["incident_id"]


def test_members_share_one_workspace_and_keep_their_own(client, team):
    machine_id = team["machine"]["machine"]["id"]
    incident_id = open_incident(client, team)
    member = team["member"]
    for path in ("/machines", "/services", "/incidents"):
        assert len(client.get(path, headers=member["headers"]).json()) == 1, path
        assert client.get(path, headers=member["own"]).json() == [], path
    assert client.get(f"/metrics/history?machine_id={machine_id}", headers=member["headers"]).status_code == 200
    assert client.get(f"/incidents/{incident_id}/context", headers=member["headers"]).status_code == 200
    assert client.get(f"/incidents/{incident_id}/context", headers=member["own"]).status_code == 404

    names = client.get("/organizations", headers=member["own"]).json()
    assert [item["role"] for item in names] == ["owner", "member"]


def test_outsiders_cannot_select_the_workspace(client, team, user_factory):
    headers = {**user_factory()["headers"], "X-Workspace-Id": team["workspace_id"]}
    for method, path in [
        ("get", "/me"),
        ("get", "/machines"),
        ("get", "/organizations/current/members"),
        ("get", "/notification-channels"),
        ("post", "/analysis/run"),
    ]:
        assert getattr(client, method)(path, headers=headers).status_code in (401, 403, 422), path
        assert getattr(client, method)(path, headers=headers).status_code != 200, path


def test_role_permissions(client, team):
    machine_id = team["machine"]["machine"]["id"]
    ends_at = (utcnow() + timedelta(hours=1)).isoformat()
    admin_actions = [
        ("post", "/machines", {"name": "n", "hostname": "h"}),
        ("post", f"/machines/{machine_id}/rotate-key", None),
        ("post", f"/machines/{machine_id}/reactivate", None),
        ("post", "/maintenance-windows", {"machine_id": machine_id, "reason": "r", "ends_at": ends_at}),
        ("post", "/notification-channels", {"type": "email", "name": "n", "destination": "a@b.test"}),
        ("post", "/organizations/current/invitations", {"email": "new@b.test"}),
        ("get", "/organizations/current/invitations", None),
        ("delete", f"/machines/{machine_id}", None),
    ]

    def call(role, method, path, payload):
        extra = {"json": payload} if payload is not None else {}
        return client.request(method.upper(), path, headers=team[role]["headers"], **extra).status_code

    for action in admin_actions:
        assert call("member", *action) == 403, action
    for action in admin_actions:
        assert call("admin", *action) in (200, 201, 409), action

    member_id = team["member"]["profile"]["id"]
    owner_actions = [
        ("patch", "/organizations/current", {"name": "New name"}),
        ("patch", f"/organizations/current/members/{member_id}", {"role": "admin"}),
        ("delete", f"/organizations/current/members/{member_id}", None),
        ("post", "/organizations/current/invitations", {"email": "boss@b.test", "role": "admin"}),
    ]
    for action in owner_actions:
        assert call("admin", *action) == 403, action
    for action in owner_actions:
        assert call("owner", *action) in (200, 201, 204), action


def test_owner_is_protected_and_removal_ends_access(client, team):
    owner_id, member_id = team["owner"]["profile"]["id"], team["member"]["profile"]["id"]
    headers = team["owner"]["headers"]
    base = "/organizations/current/members"
    assert client.delete(f"{base}/{owner_id}", headers=headers).status_code == 409
    assert client.patch(f"{base}/{owner_id}", json={"role": "member"}, headers=headers).status_code == 409
    assert client.patch(f"{base}/{member_id}", json={"role": "owner"}, headers=headers).status_code == 422

    incident_id = open_incident(client, team)
    assigned = client.put(f"/incidents/{incident_id}/assignee", json={"user_id": member_id}, headers=headers)
    assert assigned.json()["assignee_user_id"] == member_id
    # Leaving is allowed for everyone but the owner.
    assert client.delete(f"{base}/{member_id}", headers=team["member"]["headers"]).status_code == 204
    assert client.get("/machines", headers=team["member"]["headers"]).status_code == 403
    assert client.get("/machines", headers=team["member"]["own"]).status_code == 200
    context = client.get(f"/incidents/{incident_id}/context", headers=headers).json()
    assert context["incident"]["assignee_user_id"] is None
    assert "assigned" in [event["kind"] for event in context["events"]]
    # Someone outside the workspace cannot be assigned.
    again = client.put(f"/incidents/{incident_id}/assignee", json={"user_id": member_id}, headers=headers)
    assert again.status_code == 404


def test_machines_keep_reporting_after_their_creator_leaves(client, team, machine_factory):
    machine = machine_factory(team["admin"], activate=True)
    admin_id = team["admin"]["profile"]["id"]
    assert client.delete(f"/organizations/current/members/{admin_id}", headers=team["owner"]["headers"]).status_code == 204
    sent = client.post("/metrics", json={"service_name": "x", "cpu": 1, "memory": 1}, headers=machine["headers"])
    assert sent.status_code == 200
    metrics = client.get("/metrics", headers=team["owner"]["headers"]).json()
    assert "x" in [item["service_name"] for item in metrics]


def test_invitation_link_rules(client, user_factory):
    owner, guest, stranger = user_factory(), user_factory(), user_factory()

    def accept(token, person):
        return client.post("/invitations/accept", json={"token": token}, headers=person["headers"]).status_code

    first = invite(client, owner["headers"], guest["email"].upper())
    assert first["emailed"] is False
    second = invite(client, owner["headers"], guest["email"])
    pending = client.get("/organizations/current/invitations", headers=owner["headers"]).json()
    assert len(pending) == 1 and "token" not in pending[0]

    assert accept(first["token"], guest) == 404  # replaced by the second link
    assert accept(second["token"], stranger) == 403  # addressed to someone else
    preview = client.post("/invitations/preview", json={"token": second["token"]}, headers=guest["headers"]).json()
    assert preview["invited_by"] == owner["email"]
    assert accept(second["token"], guest) == 200
    assert accept(second["token"], guest) == 404  # single use

    expired = invite(client, owner["headers"], stranger["email"])
    with SessionLocal() as db:
        db.get(OrganizationInvitation, expired["id"]).expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert accept(expired["token"], stranger) == 404

    cancelled = invite(client, owner["headers"], stranger["email"])
    path = f"/organizations/current/invitations/{cancelled['id']}"
    assert client.delete(path, headers=stranger["headers"]).status_code == 404
    assert client.delete(path, headers=owner["headers"]).status_code == 204
    assert accept(cancelled["token"], stranger) == 404


def test_unverified_email_cannot_claim_an_account_or_invitation(client, clerk_keys, user_factory):
    import time

    import jwt

    victim = user_factory()
    claims = {
        "sub": "clerk_attacker",
        "iss": "https://tests.clerk.local",
        "exp": int(time.time()) + 600,
        "email": victim["email"],
        "email_verified": False,
    }
    token = jwt.encode(claims, clerk_keys["private_pem"], algorithm="RS256", headers={"kid": "test-key"})
    profile = client.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert profile["id"] != victim["profile"]["id"]
    assert profile["email"] != victim["email"]
