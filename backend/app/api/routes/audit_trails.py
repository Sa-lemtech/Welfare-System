from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.permissions import PermissionChecker, Permissions
from app.core.security import get_current_user
from app.models.database_models import AuditTrail, User
from app.schemas.schemas import AuditTrailResponse

router = APIRouter(prefix="/audit-trails", tags=["Audit Trails"])

@router.get("/", response_model=List[AuditTrailResponse])
async def list_audit_trails(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.AUDIT_LOG_VIEW))
):
    """
    Retrieves all admin accountability logs (audit trails).
    """
    result = await db.execute(select(AuditTrail).order_by(AuditTrail.timestamp.desc()))
    return result.scalars().all()
