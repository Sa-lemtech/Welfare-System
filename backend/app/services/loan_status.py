from decimal import Decimal
from datetime import datetime
from uuid import UUID
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.database_models import Loan
from app.services.ledger_engine import LedgerEngine
from app.core.config import settings

class LoanStatusService:
    @classmethod
    async def check_eligibility(cls, db: AsyncSession, member_id: UUID, exclude_loan_id: Optional[UUID] = None) -> dict:
        """
        Evaluates a member's loan eligibility.
        - Limit = 3x total savings
        - Must not have active overdue loans or any arrears
        """
        savings_balance = await LedgerEngine.get_member_savings_balance(db, member_id)
        max_loan_limit = savings_balance * Decimal(str(settings.LOAN_ELIGIBILITY_MULTIPLIER))
        
        # Check active and overdue loans
        query = select(Loan).filter(
            Loan.member_id == member_id,
            Loan.status.in_(["ACTIVE", "OVERDUE", "APPROVED"])
        )
        if exclude_loan_id:
            query = query.filter(Loan.id != exclude_loan_id)
        res = await db.execute(query)
        active_loans = res.scalars().all()
        
        has_active_loans = len(active_loans) > 0
        has_overdue_loans = False
        arrears_amount = Decimal("0.00")
        reasons = []
        
        now = datetime.utcnow()
        for loan in active_loans:
            is_overdue = (
                loan.status == "OVERDUE" or 
                (loan.due_date is not None and loan.due_date < now and (loan.outstanding_principal + loan.outstanding_interest) > 0)
            )
            if is_overdue:
                has_overdue_loans = True
                arrears_amount += (loan.outstanding_principal + loan.outstanding_interest)
                reasons.append(f"Loan {str(loan.id)[:8]} is overdue with balance {loan.outstanding_principal + loan.outstanding_interest}")
        
        if has_overdue_loans:
            reasons.append("Member has active overdue loans or arrears.")
            
        eligible = (max_loan_limit > 0) and not has_overdue_loans and not has_active_loans
        
        if max_loan_limit <= 0:
            reasons.append("Member has zero or negative savings balance.")
            
        if has_active_loans and not has_overdue_loans:
            reasons.append("Member already has an active loan.")
            eligible = False
            
        return {
            "eligible": eligible,
            "savings_balance": savings_balance,
            "max_loan_limit": max_loan_limit,
            "has_active_loans": has_active_loans,
            "has_overdue_loans": has_overdue_loans,
            "arrears_amount": arrears_amount,
            "reasons": reasons
        }
