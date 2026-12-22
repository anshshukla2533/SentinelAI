"""Routes for workspaces, members, invitations, and incident assignment."""

import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from .auth import PLACEHOLDER_EMAIL_DOMAIN, get_current_user, get_db, membership_role, require_admin, require_owner
from .core import config
from .core.time import as_utc, utcnow
from .incidents import add_event
from .models import Incident, Organization, OrganizationInvitation, OrganizationMember, User
from .notifications import DeliveryError, send_email
from .schemas import OrganizationUpdate
from .schemas.team import AssigneeUpdate, InvitationCreate, InvitationToken, MemberRoleUpdate

router = APIRouter()

INVITATION_DAYS = 7
MAX_PENDING_INVITATIONS = 20


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _serialize_organization(organization: Organization, role: str) -> dict:
    return {
        "id": organization.id,
        "name": organization.name,
        "created_at": organization.created_at,
        "role": role,
    }


def _serialize_invitation(invitation: OrganizationInvitation) -> dict:
    return {
        "id": invitation.id,
        "email": invitation.email,
        "role": invitation.role,
        "expires_at": invitation.expires_at,
    }


# --- Workspaces ---


@router.get("/organizations")
def list_organizations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every workspace this person can open, their own first."""
    rows = (
        db.query(Organization, OrganizationMember.role)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .filter(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.id)
        .all()
    )
    rows.sort(key=lambda row: row[0].id != user.default_organization_id)
    return [_serialize_organization(organization, role) for organization, role in rows]


@router.get("/organizations/current")
def get_current_organization(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _serialize_organization(db.get(Organization, user.workspace_id), user.workspace_role)


@router.patch("/organizations/current")
def rename_organization(
    payload: OrganizationUpdate,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Organization name cannot be empty")
    organization = db.get(Organization, user.workspace_id)
    organization.name = name
    db.commit()
    return _serialize_organization(organization, user.workspace_role)


# --- Members ---


@router.get("/organizations/current/members")
def list_members(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(OrganizationMember, User.email)
        .join(User, User.id == OrganizationMember.user_id)
        .filter(OrganizationMember.organization_id == user.workspace_id)
        .order_by(OrganizationMember.id)
        .all()
    )
    return [
        {"user_id": member.user_id, "email": email, "role": member.role, "joined_at": member.created_at}
        for member, email in rows
    ]


def _member_or_404(db: Session, user: User, user_id: int) -> OrganizationMember:
    member = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.organization_id == user.workspace_id, OrganizationMember.user_id == user_id)
        .first()
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.role == "owner":
        raise HTTPException(status_code=409, detail="The workspace owner cannot be changed or removed")
    return member


@router.patch("/organizations/current/members/{user_id}")
def change_member_role(
    user_id: int,
    payload: MemberRoleUpdate,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    member = _member_or_404(db, user, user_id)
    member.role = payload.role
    db.commit()
    return {"user_id": member.user_id, "role": member.role}


@router.delete("/organizations/current/members/{user_id}", status_code=204)
def remove_member(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The owner can remove anyone else. Everyone else can only leave."""
    if user_id != user.id and user.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Only the workspace owner can remove members")
    member = _member_or_404(db, user, user_id)
    db.execute(
        update(Incident)
        .where(
            Incident.organization_id == user.workspace_id,
            Incident.assignee_user_id == user_id,
            Incident.status != "resolved",
        )
        .values(assignee_user_id=None)
    )
    db.delete(member)
    db.commit()


# --- Invitations ---


@router.get("/organizations/current/invitations")
def list_invitations(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    invitations = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.organization_id == user.workspace_id,
            OrganizationInvitation.expires_at > utcnow(),
        )
        .order_by(OrganizationInvitation.id)
    )
    return [_serialize_invitation(invitation) for invitation in invitations]


@router.post("/organizations/current/invitations", status_code=201)
def invite_member(
    payload: InvitationCreate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.role == "admin" and user.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Only the workspace owner can invite admins")
    already_member = (
        db.query(OrganizationMember.id)
        .join(User, User.id == OrganizationMember.user_id)
        .filter(OrganizationMember.organization_id == user.workspace_id, User.email == payload.email)
        .first()
    )
    if already_member:
        raise HTTPException(status_code=409, detail="This person is already a member")

    # A new invitation replaces an earlier one, so an old link stops working.
    db.execute(
        delete(OrganizationInvitation).where(
            OrganizationInvitation.organization_id == user.workspace_id,
            (OrganizationInvitation.email == payload.email) | (OrganizationInvitation.expires_at <= utcnow()),
        )
    )
    pending = (
        db.query(OrganizationInvitation)
        .filter(OrganizationInvitation.organization_id == user.workspace_id)
        .count()
    )
    if pending >= MAX_PENDING_INVITATIONS:
        raise HTTPException(status_code=409, detail="Too many pending invitations. Cancel some first.")

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(
        organization_id=user.workspace_id,
        email=payload.email,
        role=payload.role,
        token_hash=_hash(token),
        invited_by_user_id=user.id,
        expires_at=utcnow() + timedelta(days=INVITATION_DAYS),
    )
    db.add(invitation)
    db.commit()

    organization = db.get(Organization, user.workspace_id)
    emailed = False
    if config.get_smtp_settings():
        try:
            send_email(
                payload.email,
                f"{user.email} invited you to {organization.name}",
                f"{user.email} invited you to the SentinelAI workspace \"{organization.name}\".\n\n"
                f"Join here: {config.ALLOWED_ORIGINS[0]}/invite#{token}\n\n"
                f"The link works once and expires in {INVITATION_DAYS} days. "
                "If you did not expect this, ignore this email.",
            )
            emailed = True
        except DeliveryError:
            # The inviter still gets the link and is told that no email was sent.
            pass
    return {**_serialize_invitation(invitation), "token": token, "emailed": emailed}


@router.delete("/organizations/current/invitations/{invitation_id}", status_code=204)
def cancel_invitation(invitation_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    deleted = db.execute(
        delete(OrganizationInvitation).where(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == user.workspace_id,
        )
    ).rowcount
    if not deleted:
        raise HTTPException(status_code=404, detail="Invitation not found")
    db.commit()


def _usable_invitation(db: Session, user: User, token: str) -> OrganizationInvitation:
    invitation = (
        db.query(OrganizationInvitation).filter(OrganizationInvitation.token_hash == _hash(token)).first()
    )
    if invitation is None or as_utc(invitation.expires_at) <= utcnow():
        raise HTTPException(status_code=404, detail="This invitation has expired, was cancelled, or was already used")
    if user.email.endswith(PLACEHOLDER_EMAIL_DOMAIN):
        raise HTTPException(
            status_code=403,
            detail="Your sign-in does not include a verified email address, so it cannot be matched to this invitation. "
            "Ask whoever runs this server to add the email claims to the Clerk session token.",
        )
    if invitation.email != user.email:
        raise HTTPException(
            status_code=403,
            detail=f"This invitation is for another address. You are signed in as {user.email}.",
        )
    return invitation


@router.post("/invitations/preview")
def preview_invitation(
    payload: InvitationToken,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invitation = _usable_invitation(db, user, payload.token)
    return {
        "organization_name": db.get(Organization, invitation.organization_id).name,
        "role": invitation.role,
        "invited_by": db.get(User, invitation.invited_by_user_id).email,
    }


@router.post("/invitations/accept")
def accept_invitation(
    payload: InvitationToken,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    invitation = _usable_invitation(db, user, payload.token)
    organization_id, role = invitation.organization_id, invitation.role
    # Deleting first makes the link single-use even when two requests arrive together.
    used = db.execute(delete(OrganizationInvitation).where(OrganizationInvitation.id == invitation.id)).rowcount
    if not used:
        raise HTTPException(status_code=404, detail="This invitation was already used")
    if membership_role(db, user.id, organization_id) is None:
        db.add(OrganizationMember(organization_id=organization_id, user_id=user.id, role=role))
    db.commit()
    return _serialize_organization(
        db.get(Organization, organization_id), membership_role(db, user.id, organization_id)
    )


# --- Incident assignment ---


@router.put("/incidents/{incident_id}/assignee")
def assign_incident(
    incident_id: int,
    payload: AssigneeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = (
        db.query(Incident)
        .filter(Incident.id == incident_id, Incident.organization_id == user.workspace_id)
        .first()
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if payload.user_id is not None and membership_role(db, payload.user_id, user.workspace_id) is None:
        raise HTTPException(status_code=404, detail="Member not found")

    if incident.assignee_user_id != payload.user_id:
        incident.assignee_user_id = payload.user_id
        message = "Unassigned."
        if payload.user_id is not None:
            message = f"Assigned to {db.get(User, payload.user_id).email}."
        add_event(db, incident, "assigned", message, actor=user.email)
        db.commit()
    return {"id": incident.id, "assignee_user_id": incident.assignee_user_id}
