from decimal import Decimal
import logging
from datetime import datetime
from dateutil.relativedelta import relativedelta
from typing import List, Optional, Tuple
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.models.database_models import Loan, Member, LoanRepayment
from app.core.config import settings
from app.services.ledger_engine import LedgerEngine
from app.services.audit_engine import AuditEngine

logger = logging.getLogger(__name__)

class LoanEngine:
    @classmethod
    async def get_eligibility(cls, db: AsyncSession, member_id: UUID) -> Tuple[Decimal, Decimal]:
        """
        Returns (savings_balance, max_loan_limit) for a given member.
        Limit = Savings Balance * settings.LOAN_ELIGIBILITY_MULTIPLIER
        """
        savings_balance = await LedgerEngine.get_member_savings_balance(db, member_id)
        max_loan_limit = savings_balance * Decimal(str(settings.LOAN_ELIGIBILITY_MULTIPLIER))
        return savings_balance, max_loan_limit

    @classmethod
    async def apply_for_loan(
        cls, 
        db: AsyncSession, 
        member_id: UUID, 
        principal_amount: Decimal, 
        duration_months: int
    ) -> Loan:
        """
        Creates a loan application. Asserts member exists and checks basic limits.
        """
        # Verify member exists and is approved
        member_q = await db.execute(select(Member).filter(Member.id == member_id))
        member = member_q.scalars().first()
        if not member:
            raise ValueError("Member not found.")
        if member.status != "APPROVED":
            raise ValueError(f"Member is not approved. Current status: {member.status}")

        savings_balance_kes, limit = await cls.get_eligibility(db, member_id)
        if principal_amount > limit:
            raise ValueError(f"Requested principal {principal_amount} exceeds eligibility limit of {limit} (derived from savings {savings_balance_kes}).")

        # Flat interest rate calculation: default 1% flat monthly rate
        interest_rate = Decimal(str(settings.DEFAULT_LOAN_INTEREST_RATE))
        total_interest = principal_amount * interest_rate * duration_months

        # Get member's active loan balance
        loans_q = await db.execute(
            select(Loan).filter(Loan.member_id == member_id, Loan.status.in_(["ACTIVE", "OVERDUE"]))
        )
        active_loans = loans_q.scalars().all()
        loan_balance_kes = sum((l.outstanding_principal + l.outstanding_interest) for l in active_loans)
        has_overdue = any(l.status == "OVERDUE" for l in active_loans)

        # 1. Run automated pre-qualification logic using Gemini
        prequal_status = "Not Qualified"
        risk_score = "HIGH"
        reasoning = "Automatic pre-qualification evaluation."

        if settings.GEMINI_API_KEY:
            import anyio
            import json
            import re
            from google import genai
            try:
                client = genai.Client(api_key=settings.GEMINI_API_KEY)
                system_prompt = (
                    "You are Kiki, the loan pre-qualification assistant.\n"
                    "Analyze the member's request against our Sacco rules to determine if they are 'Qualified' or 'Not Qualified' for the loan.\n\n"
                    "Rules:\n"
                    "1. A member is Qualified only if their requested loan amount is <= 3 times their savings balance.\n"
                    "2. A member is Not Qualified if they have any active overdue loans, or if their requested loan amount exceeds 3 times their savings.\n\n"
                    "Response format: JSON object with keys:\n"
                    "- status: 'Qualified' or 'Not Qualified'\n"
                    "- reasoning: A brief one-sentence explanation of the decision.\n"
                )
                user_prompt = (
                    f"Requested Amount: KES {principal_amount:,.2f}\n"
                    f"Savings Balance: KES {savings_balance_kes:,.2f}\n"
                    f"Active Loan Balance: KES {loan_balance_kes:,.2f}\n"
                    f"Has Overdue Loan: {has_overdue}\n"
                )

                # Execute Gemini API call in threadpool to avoid blocking event loop
                response = await anyio.to_thread.run_sync(
                    lambda: client.models.generate_content(
                        model="gemini-3.5-flash",
                        contents=f"{system_prompt}\n\n{user_prompt}"
                    )
                )
                ai_text = response.text or ""
                
                match = re.search(r'\{.*\}', ai_text, re.DOTALL)
                if match:
                    data = json.loads(match.group(0))
                    prequal_status = data.get("status", "Not Qualified")
                    reasoning = data.get("reasoning", "Prequalification check processed.")
                    if prequal_status not in ["Qualified", "Not Qualified"]:
                        prequal_status = "Not Qualified"
            except Exception as e:
                logger.error(f"Error calling Gemini in pre-qualification: {e}")
                # Rule-based fallback if API fails
                if principal_amount <= savings_balance_kes * 3 and not has_overdue:
                    prequal_status = "Qualified"
                    reasoning = "Qualified based on rule calculation (Gemini API offline)."
                else:
                    prequal_status = "Not Qualified"
                    reasoning = "Not Qualified based on rule calculation (Gemini API offline)."
        else:
            # Rule-based fallback if no API key is configured
            if principal_amount <= savings_balance_kes * 3 and not has_overdue:
                prequal_status = "Qualified"
                reasoning = "Qualified based on rule calculation."
            else:
                prequal_status = "Not Qualified"
                reasoning = "Not Qualified based on rule check."

        if prequal_status == "Qualified":
            risk_score = "LOW"
        else:
            risk_score = "HIGH"

        loan = Loan(
            member_id=member_id,
            principal_amount=principal_amount,
            interest_rate=interest_rate,
            duration_months=duration_months,
            outstanding_principal=principal_amount,
            outstanding_interest=total_interest,
            status="PENDING",
            prequalification_status=prequal_status,
            risk_score=risk_score,
            risk_explanation=reasoning
        )
        db.add(loan)
        await db.flush() # Populate loan.id
        
        # Log audit action
        await AuditEngine.log_action(
            db=db,
            action="LOAN_APPLY",
            member_id=member_id,
            new_state={"loan_id": loan.id, "principal": principal_amount, "duration": duration_months, "prequalification_status": prequal_status}
        )
        
        return loan

    @classmethod
    async def process_approval(
        cls,
        db: AsyncSession,
        loan_id: UUID,
        approved: bool,
        risk_score: str,
        risk_explanation: str,
        officer_id: UUID
    ) -> Loan:
        """
        Approves or rejects a loan application.
        """
        q = await db.execute(select(Loan).filter(Loan.id == loan_id))
        loan = q.scalars().first()
        if not loan:
            raise ValueError("Loan not found.")
        if loan.status != "PENDING":
            raise ValueError(f"Loan is not in PENDING state. Current status: {loan.status}")

        prev_state = {"status": loan.status}
        
        if approved:
            loan.status = "APPROVED"
            loan.approved_by = officer_id
            loan.approved_at = datetime.utcnow()
        else:
            loan.status = "REJECTED"
            loan.outstanding_principal = Decimal("0.00")
            loan.outstanding_interest = Decimal("0.00")
            
        loan.risk_score = risk_score
        loan.risk_explanation = risk_explanation
        
        await db.flush()
        
        await AuditEngine.log_action(
            db=db,
            action="LOAN_APPROVAL" if approved else "LOAN_REJECTION",
            user_id=officer_id,
            member_id=loan.member_id,
            previous_state=prev_state,
            new_state={"loan_id": loan.id, "status": loan.status, "risk_score": risk_score}
        )
        return loan

    @classmethod
    async def disburse_loan(
        cls,
        db: AsyncSession,
        loan_id: UUID,
        officer_id: UUID,
        super_admin_override: bool = False,
        override_memo: Optional[str] = None
    ) -> Loan:
        """
        Disburses an approved loan. Sets due date, triggers B2C payout, and posts double-entry transaction.
        Checks eligibility unless super_admin_override is active.
        """
        from app.services.loan_status import LoanStatusService
        
        q = await db.execute(select(Loan).filter(Loan.id == loan_id))
        loan = q.scalars().first()
        if not loan:
            raise ValueError("Loan not found.")
        if loan.status != "APPROVED":
            raise ValueError(f"Loan must be APPROVED before disbursement. Current: {loan.status}")

        # Check eligibility
        eligibility = await LoanStatusService.check_eligibility(db, loan.member_id, exclude_loan_id=loan.id)
        
        # We need to block if they are not eligible (except if it is just "already has an active loan", wait)
        # Actually if they are not eligible for ANY reason, we require super admin override.
        if not eligibility["eligible"]:
            if not super_admin_override:
                reasons_str = ", ".join(eligibility["reasons"])
                raise ValueError(f"Member is not eligible for disbursal: {reasons_str}. Super Admin override required.")
            if not override_memo:
                raise ValueError("Super Admin override requires a mandatory custom memo log.")

        prev_state = {"status": loan.status}
        
        # Set due date
        loan.due_date = datetime.utcnow() + relativedelta(months=loan.duration_months)
        loan.status = "ACTIVE"
        
        # Post disbursement to General Ledger
        await LedgerEngine.post_loan_disbursement(
            db=db,
            member_id=loan.member_id,
            loan_id=loan.id,
            principal_amount=loan.principal_amount,
            posted_by=officer_id
        )

        # Trigger simulated or real B2C payout
        member_q = await db.execute(select(Member).filter(Member.id == loan.member_id))
        member = member_q.scalars().first()
        if not member:
            raise ValueError("Member associated with the loan was not found.")
            
        from app.services.mpesa_service import MpesaService
        payout_res = await MpesaService.initiate_b2c_payout(
            db=db,
            member_id=loan.member_id,
            amount=loan.principal_amount,
            phone_number=member.phone_number,
            reference_id=loan.id,
            reference_type="LOAN_DISBURSEMENT"
        )
        
        await db.flush()
        
        audit_details = f"B2C Payout transaction ID: {payout_res.get('TransactionID', 'PENDING')}"
        if super_admin_override:
            audit_details += f" | Super Admin Override Memo: {override_memo}"
            
        await AuditEngine.log_action(
            db=db,
            action="LOAN_SUPER_ADMIN_OVERRIDE" if super_admin_override else "LOAN_DISBURSED",
            user_id=officer_id,
            member_id=loan.member_id,
            previous_state=prev_state,
            new_state={"loan_id": loan.id, "status": loan.status, "due_date": loan.due_date}
        )
        return loan

    @classmethod
    async def apply_repayment(
        cls,
        db: AsyncSession,
        loan_id: UUID,
        amount: Decimal,
        transaction_reference: str,
        posted_by: Optional[UUID] = None
    ) -> LoanRepayment:
        """
        Applies a loan payment against outstanding interest, principal, and penalties.
        Updates Loan balances and writes general ledger entries.
        """
        q = await db.execute(select(Loan).filter(Loan.id == loan_id))
        loan = q.scalars().first()
        if not loan:
            raise ValueError("Loan not found.")
        if loan.status not in ["ACTIVE", "OVERDUE"]:
            raise ValueError(f"Cannot repay loan in status: {loan.status}")

        remaining = amount
        penalty_paid = Decimal("0.00")
        
        # 1. Pay Interest portion first
        interest_paid = min(remaining, loan.outstanding_interest)
        loan.outstanding_interest -= interest_paid
        remaining -= interest_paid
        
        # 2. Pay Principal portion second
        principal_paid = min(remaining, loan.outstanding_principal)
        loan.outstanding_principal -= principal_paid
        remaining -= principal_paid
        
        # 3. Surplus goes to savings (or penalty payment if configured, but let's assume no penalties or track surplus as savings deposit)
        surplus = remaining
        
        # Create repayment record
        repayment = LoanRepayment(
            loan_id=loan.id,
            amount=amount - surplus, # actual amount applied to loan
            principal_portion=principal_paid,
            interest_portion=interest_paid,
            penalty_portion=penalty_paid,
            transaction_reference=transaction_reference
        )
        db.add(repayment)
        
        # Post double-entry accounting records
        await LedgerEngine.post_loan_repayment(
            db=db,
            member_id=loan.member_id,
            loan_id=loan.id,
            principal_paid=principal_paid,
            interest_paid=interest_paid,
            penalty_paid=penalty_paid,
            reference_id=repayment.id,
            reference_type="LOAN_REPAYMENT",
            posted_by=posted_by
        )

        # Handle surplus (if any) by posting it as a member contribution
        if surplus > 0:
            await LedgerEngine.post_contribution(
                db=db,
                member_id=loan.member_id,
                amount=surplus,
                reference_id=repayment.id,
                reference_type="LOAN_SURPLUS_DEPOSIT",
                posted_by=posted_by
            )

        # Update loan status if fully cleared
        if loan.outstanding_principal == 0 and loan.outstanding_interest == 0:
            loan.status = "FULLY_PAID"

        await db.flush()

        await AuditEngine.log_action(
            db=db,
            action="LOAN_REPAYMENT",
            user_id=posted_by,
            member_id=loan.member_id,
            new_state={
                "loan_id": loan.id,
                "repayment_id": repayment.id,
                "amount": amount,
                "applied_principal": principal_paid,
                "applied_interest": interest_paid,
                "surplus_savings": surplus,
                "outstanding_principal": loan.outstanding_principal,
                "status": loan.status
            }
        )
        return repayment
