"""Routes for machines, their codes, and agent downloads."""

import re
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .audit import record
from .auth import (
    create_machine_api_key,
    get_agent_machine,
    get_current_user,
    get_db,
    hash_machine_api_key,
    require_admin,
)
from .core.time import utcnow
from .models import Machine, Organization, User
from .offline import connection_status, mark_recovered
from .schemas import MachineCreate, MachineCreateResponse
from .tenancy import tenant_clause

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOWNLOADABLE_AGENT_FILES = {
    "agent.py": PROJECT_ROOT / "agent" / "agent.py",
    "requirements.txt": PROJECT_ROOT / "agent" / "requirements.txt",
    "sentinel-agent.exe": PROJECT_ROOT / "agent" / "dist" / "sentinel-agent.exe",
}


@lru_cache(maxsize=1)
def current_agent_version() -> str | None:
    """The version of the agent this server hands out."""
    try:
        source = DOWNLOADABLE_AGENT_FILES["agent.py"].read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r'^AGENT_VERSION = "([^"]+)"', source, re.MULTILINE)
    return match.group(1) if match else None


def serialize_machine(machine: Machine):
    return {
        "id": machine.id,
        "organization_id": machine.organization_id,
        "created_by_user_id": machine.created_by_user_id,
        "name": machine.name,
        "hostname": machine.hostname,
        "key_prefix": machine.key_prefix,
        "status": machine.status,
        "connection_status": connection_status(machine),
        "offline_since": machine.offline_since,
        "last_seen_at": machine.last_seen_at,
        "created_at": machine.created_at,
        "agent_version": machine.agent_version,
        # An agent that never connected is not outdated, it is not installed yet.
        "agent_outdated": machine.last_seen_at is not None and machine.agent_version != current_agent_version(),
    }


@router.get("/agent/verify")
def verify_agent_machine(
    machine: Machine = Depends(get_agent_machine),
    db: Session = Depends(get_db),
):
    organization = db.query(Organization).filter(Organization.id == machine.organization_id).first()
    if organization is None:
        raise HTTPException(status_code=401, detail="Machine organization not found")

    machine.last_seen_at = utcnow()
    db.commit()
    return {
        "name": machine.name,
        "organization_name": organization.name,
    }


@router.get("/machines")
def get_machines(
    current_user: User = Depends(get_current_user),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    machines = (
        db.query(Machine)
        .filter(tenant_clause(Machine, current_user))
        .order_by(Machine.created_at.desc(), Machine.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [serialize_machine(machine) for machine in machines]


@router.post("/machines", response_model=MachineCreateResponse)
def create_machine(
    payload: MachineCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    organization_id = current_user.workspace_id
    existing_machine = (
        db.query(Machine)
        .filter(
            Machine.organization_id == organization_id,
            Machine.name == payload.name,
            Machine.hostname == payload.hostname,
        )
        .first()
    )
    if existing_machine is not None:
        raise HTTPException(status_code=409, detail="Machine already exists")

    machine_api_key = create_machine_api_key()
    machine = Machine(
        organization_id=organization_id,
        created_by_user_id=current_user.id,
        name=payload.name,
        hostname=payload.hostname,
        api_key_hash=hash_machine_api_key(machine_api_key),
        key_prefix=machine_api_key[:19],
        status="pending",
    )
    db.add(machine)
    record(db, current_user, f"Added machine {machine.name}")
    db.commit()
    db.refresh(machine)

    return {
        "machine": serialize_machine(machine),
        "machine_api_key": machine_api_key,
    }


@router.post("/machines/{machine_id}/rotate-key")
def rotate_machine_key(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    machine = (
        db.query(Machine)
        .filter(
            Machine.id == machine_id,
            tenant_clause(Machine, current_user),
        )
        .first()
    )
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")

    if machine.status == "revoked":
        raise HTTPException(
            status_code=409,
            detail="Machine is revoked. Reactivate it before issuing a new key.",
        )

    new_machine_api_key = create_machine_api_key()
    machine.api_key_hash = hash_machine_api_key(new_machine_api_key)
    machine.key_prefix = new_machine_api_key[:19]
    record(db, current_user, f"Issued a new code for {machine.name}")
    db.commit()
    db.refresh(machine)

    return {
        "machine": serialize_machine(machine),
        "machine_api_key": new_machine_api_key,
    }


@router.post("/machines/{machine_id}/reactivate", response_model=MachineCreateResponse)
def reactivate_machine(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    machine = (
        db.query(Machine)
        .filter(
            Machine.id == machine_id,
            tenant_clause(Machine, current_user),
        )
        .first()
    )
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")

    if machine.status != "revoked":
        raise HTTPException(status_code=409, detail="Machine is not revoked")

    new_machine_api_key = create_machine_api_key()
    machine.api_key_hash = hash_machine_api_key(new_machine_api_key)
    machine.key_prefix = new_machine_api_key[:19]
    machine.status = "pending"
    record(db, current_user, f"Reactivated machine {machine.name}")
    db.commit()
    db.refresh(machine)

    return {
        "machine": serialize_machine(machine),
        "machine_api_key": new_machine_api_key,
    }


@router.delete("/machines/{machine_id}")
def revoke_machine(
    machine_id: UUID,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    machine = (
        db.query(Machine)
        .filter(
            Machine.id == machine_id,
            Machine.organization_id == current_user.workspace_id,
        )
        .first()
    )
    if machine is None:
        raise HTTPException(status_code=404, detail="Machine not found")

    machine.status = "revoked"
    mark_recovered(db, machine, "Machine was revoked.")
    record(db, current_user, f"Revoked machine {machine.name}")
    db.commit()
    return {"message": "Machine revoked", "machine_id": machine.id}


@router.get("/install-agent.sh")
def download_installer():
    installer_path = PROJECT_ROOT / "scripts" / "install-agent.sh"

    if not installer_path.exists():
        raise HTTPException(status_code=404, detail="Installer not found")

    return FileResponse(
        installer_path,
        media_type="text/x-shellscript",
        filename="install-agent.sh",
    )


@router.get("/downloads/agent/{filename}")
def download_agent_file(filename: str):
    file_path = DOWNLOADABLE_AGENT_FILES.get(filename)

    if file_path is None or not file_path.exists():
        raise HTTPException(status_code=404, detail="Agent file not found")

    if filename.endswith(".exe"):
        media_type = "application/octet-stream"
    elif filename.endswith(".py"):
        media_type = "text/x-python"
    else:
        media_type = "text/plain"
    return FileResponse(file_path, media_type=media_type, filename=filename)
