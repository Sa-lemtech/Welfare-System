from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
import logging

logger = logging.getLogger(__name__)

from app.core.database import get_db
from app.core.permissions import PermissionChecker, Permissions
from app.core.security import get_current_user
from app.models.database_models import Loan, User
from app.schemas.schemas import (
    LoanCreate, LoanResponse, LoanApproval, LoanRepaymentCreate, 
    LoanRepaymentResponse, LoanDisbursalRequest
)
from app.services.loan_engine import LoanEngine
from app.services.risk_engine import RiskEngine
from app.services.loan_status import LoanStatusService
from app.core.decorators import accountability_log

router = APIRouter(prefix="/loans", tags=["Loans Management"])

@router.post("/", response_model=LoanResponse, status_code=status.HTTP_201_CREATED)
async def apply_for_loan(
    loan_in: LoanCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_APPLY))
):
    """
    Submits a new loan application. Verifies eligibility limits first.
    """
    try:
        loan = await LoanEngine.apply_for_loan(
            db=db,
            member_id=loan_in.member_id,
            principal_amount=loan_in.principal_amount,
            duration_months=loan_in.duration_months
        )
        return loan
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

@router.get("/", response_model=List[LoanResponse])
async def list_loans(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_VIEW))
):
    """
    Lists all loans.
    """
    result = await db.execute(select(Loan).options(selectinload(Loan.member)).order_by(Loan.created_at.desc()))
    return result.scalars().all()

@router.get("/member/{member_id}/eligibility")
async def get_member_eligibility(
    member_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_VIEW))
):
    """
    Returns computed eligibility information for a member.
    """
    try:
        eligibility = await LoanStatusService.check_eligibility(db, member_id)
        return eligibility
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/{loan_id}", response_model=LoanResponse)
async def get_loan_details(
    loan_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_VIEW))
):
    """
    Retrieves full details of a single loan account.
    """
    result = await db.execute(select(Loan).filter(Loan.id == loan_id))
    loan = result.scalars().first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan record not found.")
    return loan

@router.post("/{loan_id}/evaluate-risk", response_model=dict)
async def evaluate_loan_risk(
    loan_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_VIEW))
):
    """
    Triggers risk profiling calculations for a pending loan application.
    """
    q = await db.execute(select(Loan).filter(Loan.id == loan_id))
    loan = q.scalars().first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
        
    risk_score, risk_exp = await RiskEngine.evaluate_member_risk(
        db=db,
        member_id=loan.member_id,
        requested_amount=loan.principal_amount
    )
    return {"loan_id": loan_id, "risk_score": risk_score, "risk_explanation": risk_exp}

@router.post("/{loan_id}/approve", response_model=LoanResponse)
async def approve_loan(
    loan_id: UUID,
    approval: LoanApproval,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_APPROVE))
):
    """
    Approves or Rejects a loan application.
    If no risk parameters are provided in body, evaluates them automatically.
    """
    q = await db.execute(select(Loan).filter(Loan.id == loan_id))
    loan = q.scalars().first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")

    score = approval.risk_score
    explanation = approval.risk_explanation

    if not score or not explanation:
        # Run automatic risk engine
        score, explanation = await RiskEngine.evaluate_member_risk(
            db=db,
            member_id=loan.member_id,
            requested_amount=loan.principal_amount
        )

    is_approved = approval.status.upper() == "APPROVED"
    
    try:
        updated_loan = await LoanEngine.process_approval(
            db=db,
            loan_id=loan_id,
            approved=is_approved,
            risk_score=score,
            risk_explanation=explanation,
            officer_id=current_user.id
        )
        
        # Send decision notification via WhatsApp
        from app.services.whatsapp_service import WhatsappService
        from app.models.database_models import Member
        member_q = await db.execute(select(Member).filter(Member.id == updated_loan.member_id))
        member = member_q.scalars().first()
        if member:
            status_text = "APPROVED" if is_approved else "DENIED"
            msg = (
                f"Hello {member.full_name},\n\n"
                f"Your loan application of *KES {updated_loan.principal_amount:,.2f}* (Ref: {str(updated_loan.id)[:8].upper()}) "
                f"has been *{status_text}* by our credit committee.\n"
            )
            if not is_approved:
                msg += f"Reason: {explanation or 'Did not meet credit criteria.'}"
            else:
                msg += "Outstanding principal will be disbursed shortly to your registered M-Pesa mobile number."
            
            try:
                await WhatsappService.send_text_message(member.phone_number, msg)
                logger.info(f"Sent WhatsApp loan status notification to {member.phone_number}")
            except Exception as ex:
                logger.error(f"Failed to send WhatsApp status notification: {ex}")

        return updated_loan
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/{loan_id}/disburse", response_model=LoanResponse)
@accountability_log("LOAN_DISBURSEMENT")
async def disburse_loan(
    loan_id: UUID,
    disbursal_in: LoanDisbursalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_DISBURSE))
):
    """
    Disburses an approved loan. Sets repayment schedules, triggers B2C payout, and posts ledger entries.
    """
    try:
        loan = await LoanEngine.disburse_loan(
            db=db,
            loan_id=loan_id,
            officer_id=current_user.id,
            super_admin_override=disbursal_in.super_admin_override,
            override_memo=disbursal_in.override_memo
        )
        return loan
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/repay", response_model=LoanRepaymentResponse)
async def repay_loan(
    payment_in: LoanRepaymentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(PermissionChecker(Permissions.LOAN_REPAY))
):
    """
    Manually records a loan repayment transaction.
    """
    try:
        repayment = await LoanEngine.apply_repayment(
            db=db,
            loan_id=payment_in.loan_id,
            amount=payment_in.amount,
            transaction_reference=payment_in.transaction_reference,
            posted_by=current_user.id
        )
        return repayment
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
