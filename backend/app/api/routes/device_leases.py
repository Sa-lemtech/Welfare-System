from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.permissions import PermissionChecker, Permissions
from app.core.security import get_current_user
from app.models.database_models import DeviceLease, User
from app.schemas.schemas import DeviceLeaseResponse, DeviceLeaseUpdate
from app.workers.lease_worker import trigger_mock_knox_hook
from app.core.decorators import accountability_log

router = APIRouter(prefix="/device-leases", tags=["Device Lease Management"])

@router.get("/", response_model=List[DeviceLeaseResponse])
async def list_device_leases(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.DEVICE_MANAGE))
):
    """
    Lists all device leases for Lipa Mdogo Mdogo device financing.
    """
    result = await db.execute(select(DeviceLease).order_by(DeviceLease.created_at.desc()))
    return result.scalars().all()

@router.post("/{id}/override", response_model=DeviceLeaseResponse)
@accountability_log("DEVICE_LEASE_OVERRIDE")
async def override_lease_lock(
    id: UUID,
    update_in: DeviceLeaseUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.DEVICE_LOCK_OVERRIDE))
):
    """
    Manually overrides the lock state of a leased device.
    Triggers Knox lock/unlock API and logs admin action in audit trail.
    """
    query = select(DeviceLease).filter(DeviceLease.id == id)
    res = await db.execute(query)
    lease = res.scalars().first()
    if not lease:
        raise HTTPException(status_code=404, detail="Device lease record not found.")

    prev_state = lease.lock_state
    new_state = update_in.lock_state.upper()
    
    if new_state not in ["ACTIVE", "WARNING", "LOCKED"]:
        raise HTTPException(status_code=400, detail="Invalid lock state. Must be ACTIVE, WARNING, or LOCKED.")

    lease.lock_state = new_state
    
    # Trigger mock Knox hook
    is_locked = (new_state == "LOCKED")
    await trigger_mock_knox_hook(lease.device_imei, lock=is_locked)
    
    await db.flush()
    return lease
