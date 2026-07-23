from decimal import Decimal
from datetime import datetime, timedelta
from typing import Dict, Any, Tuple
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.database_models import Member, Loan, JournalEntry, GeneralLedger
from app.services.ledger_engine import LedgerEngine

class RiskEngine:
    @classmethod
    async def evaluate_member_risk(
        cls, 
        db: AsyncSession, 
        member_id: UUID, 
        requested_amount: Decimal
    ) -> Tuple[str, str]:
        """
        Evaluates a member's loan risk profile.
        Returns:
            (risk_score, risk_explanation)
            risk_score: "LOW", "MEDIUM", "HIGH"
        """
        # Fetch member info
        member_q = await db.execute(select(Member).filter(Member.id == member_id))
        member = member_q.scalars().first()
        if not member:
            return "HIGH", "Member not found in database."

        reasons = []
        risk_points = 0 # Higher points = higher risk. Max score is 100.

        # 1. Membership Duration Check
        duration_days = (datetime.utcnow() - member.created_at).days
        if duration_days < 30:
            risk_points += 30
            reasons.append(f"New member (duration: {duration_days} days).")
        elif duration_days < 90:
            risk_points += 15
            reasons.append(f"Recent member (duration: {duration_days} days).")
        else:
            reasons.append("Established membership tenure.")

        # 2. Existing Debt Exposure & Defaults
        loans_q = await db.execute(select(Loan).filter(Loan.member_id == member_id))
        loans = loans_q.scalars().all()
        
        has_overdue = False
        active_loans_count = 0
        total_outstanding_debt = Decimal("0.00")
        
        for l in loans:
            if l.status == "OVERDUE":
                has_overdue = True
            if l.status in ["ACTIVE", "OVERDUE"]:
                active_loans_count += 1
                total_outstanding_debt += (l.outstanding_principal + l.outstanding_interest)

        if has_overdue:
            risk_points += 50
            reasons.append("Member has at least one loan currently OVERDUE.")
        if active_loans_count >= 2:
            risk_points += 20
            reasons.append(f"Multiple active loans ({active_loans_count}) currently running.")

        # 3. Contributions Consistency Check
        savings_balance = await LedgerEngine.get_member_savings_balance(db, member_id)
        if savings_balance <= 0:
            risk_points += 40
            reasons.append("Zero savings or negative balance.")
        else:
            # Let's count contributions in the last 90 days
            ninety_days_ago = datetime.utcnow() - timedelta(days=90)
            savings_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.MEMBER_SAVINGS_ACCOUNT)
            
            contrib_q = await db.execute(
                select(func.count(GeneralLedger.id))
                .join(JournalEntry)
                .filter(
                    JournalEntry.member_id == member_id,
                    GeneralLedger.account_id == savings_acc.id,
                    GeneralLedger.credit > 0,
                    JournalEntry.entry_date >= ninety_days_ago
                )
            )
            contrib_count = contrib_q.scalar() or 0
            
            if contrib_count >= 3:
                # Regular monthly contributor
                reasons.append("Consistent contribution history (at least 3 deposits in the last 90 days).")
            elif contrib_count == 2:
                risk_points += 10
                reasons.append("Somewhat inconsistent contribution history (2 deposits in the last 90 days).")
            elif contrib_count == 1:
                risk_points += 25
                reasons.append("Poor contribution history (1 deposit in the last 90 days).")
            else:
                risk_points += 35
                reasons.append("No contributions recorded in the last 90 days.")

        # 4. Debt to Savings Ratio
        future_total_debt = total_outstanding_debt + requested_amount
        if savings_balance > 0:
            debt_ratio = future_total_debt / savings_balance
            if debt_ratio > Decimal("2.5"):
                risk_points += 25
                reasons.append(f"High prospective debt-to-savings ratio ({debt_ratio:.2f}x). Limit is 3.0x.")
            elif debt_ratio > Decimal("1.5"):
                risk_points += 10
                reasons.append(f"Moderate prospective debt-to-savings ratio ({debt_ratio:.2f}x).")
        else:
            debt_ratio = Decimal("99.9")

        # Compile Risk Category
        if risk_points >= 50 or has_overdue:
            category = "HIGH"
        elif risk_points >= 25:
            category = "MEDIUM"
        else:
            category = "LOW"

        explanation = f"Risk Category: {category}. Points: {risk_points}/100. Factors: " + "; ".join(reasons)
        return category, explanation
