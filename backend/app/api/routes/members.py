from typing import List
from uuid import UUID
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.permissions import PermissionChecker, Permissions
from app.core.security import get_current_user
from app.models.database_models import Member, MemberKYC, User
from app.schemas.schemas import MemberCreate, MemberResponse, MemberUpdate
from app.services.audit_engine import AuditEngine

router = APIRouter(prefix="/members", tags=["Members Management"])

@router.post("/", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
async def create_member(
    member_in: MemberCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.MEMBER_CREATE))
):
    """
    Registers a new Sacco/Welfare member. Automatically creates a pending KYC record.
    """
    # Check if phone number already registered
    phone_exists = await db.execute(select(Member).filter(Member.phone_number == member_in.phone_number))
    if phone_exists.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number already registered."
        )

    # Check if national ID already registered
    id_exists = await db.execute(select(MemberKYC).filter(MemberKYC.national_id == member_in.national_id))
    if id_exists.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="National ID already exists in the system."
        )

    member = Member(
        full_name=member_in.full_name,
        phone_number=member_in.phone_number,
        status="PENDING"
    )
    db.add(member)
    await db.flush() # Populate member.id

    kyc = MemberKYC(
        member_id=member.id,
        national_id=member_in.national_id,
        address=member_in.address,
        document_url=member_in.document_url,
        verification_status="PENDING"
    )
    db.add(kyc)
    await db.flush()

    await AuditEngine.log_action(
        db=db,
        action="MEMBER_REGISTERED",
        user_id=current_user.id,
        member_id=member.id,
        new_state=member_in
    )
    
    # Reload to ensure relationships populate
    result = await db.execute(
        select(Member).options(selectinload(Member.kyc)).filter(Member.id == member.id)
    )
    return result.scalars().first()

@router.get("/", response_model=List[MemberResponse])
async def list_members(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.MEMBER_VIEW))
):
    """
    Lists all members.
    """
    result = await db.execute(
        select(Member).options(selectinload(Member.kyc)).order_by(Member.created_at.desc())
    )
    return result.scalars().all()

@router.get("/{member_id}", response_model=MemberResponse)
async def get_member(
    member_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.MEMBER_VIEW))
):
    """
    Retrieves details of a single member.
    """
    result = await db.execute(
        select(Member).options(selectinload(Member.kyc)).filter(Member.id == member_id)
    )
    member = result.scalars().first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")
    return member

@router.patch("/{member_id}", response_model=MemberResponse)
async def update_member(
    member_id: UUID,
    member_in: MemberUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.MEMBER_UPDATE))
):
    """
    Updates member details and status.
    """
    q = await db.execute(
        select(Member).options(selectinload(Member.kyc)).filter(Member.id == member_id)
    )
    member = q.scalars().first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    prev_state = {"status": member.status, "full_name": member.full_name}

    if member_in.full_name is not None:
        member.full_name = member_in.full_name
    if member_in.phone_number is not None:
        member.phone_number = member_in.phone_number
    if member_in.status is not None:
        member.status = member_in.status

    await db.flush()

    await AuditEngine.log_action(
        db=db,
        action="MEMBER_UPDATED",
        user_id=current_user.id,
        member_id=member.id,
        previous_state=prev_state,
        new_state=member_in
    )
    
    return member

@router.post("/{member_id}/verify-kyc", response_model=MemberResponse)
async def verify_kyc(
    member_id: UUID,
    approved: bool,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.MEMBER_KYC_VERIFY))
):
    """
    Approves or rejects a member's KYC validation checks.
    """
    q = await db.execute(
        select(Member).options(selectinload(Member.kyc)).filter(Member.id == member_id)
    )
    member = q.scalars().first()
    if not member or not member.kyc:
        raise HTTPException(status_code=404, detail="KYC record not found for member.")

    prev_state = {"kyc_status": member.kyc.verification_status, "member_status": member.status}

    if approved:
        member.kyc.verification_status = "APPROVED"
        member.kyc.verified_by = current_user.id
        member.kyc.verified_at = datetime.utcnow()
        member.status = "APPROVED"
    else:
        member.kyc.verification_status = "REJECTED"
        member.status = "REJECTED"

    await db.flush()

    await AuditEngine.log_action(
        db=db,
        action="KYC_VERIFICATION",
        user_id=current_user.id,
        member_id=member.id,
        previous_state=prev_state,
        new_state={"kyc_status": member.kyc.verification_status, "member_status": member.status}
    )

    return member
