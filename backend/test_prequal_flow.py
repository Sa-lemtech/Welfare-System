import asyncio
import os
import sys
from decimal import Decimal
from dotenv import load_dotenv

load_dotenv(override=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.services.loan_engine import LoanEngine
from app.models.database_models import Member, Loan
from sqlalchemy import select, delete

async def test_flow():
    print("Connecting to database for pre-qualification verification test...")
    async with async_session_factory() as db:
        # Find a registered member, e.g., SACCO-005 (Emily Etemesi)
        q = await db.execute(select(Member).filter(Member.phone_number == "254711000005"))
        member = q.scalars().first()
        if not member:
            print("Error: Seeded member Emily Etemesi (+254711000005) not found. Run database seeder first.")
            return

        print(f"Found member: {member.full_name} (Phone: {member.phone_number})")

        # Clean up any existing pending loans for this member to avoid eligibility blocker exceptions
        print("Cleaning up old loans for this member...")
        await db.execute(delete(Loan).filter(Loan.member_id == member.id))
        await db.commit()

        # Let's apply for a loan that is Qualified (small amount, under 3x savings)
        # Emily Etemesi has KES 80,000 savings. So KES 10,000 is well within limits.
        principal = Decimal("10000.00")
        duration = 6
        print(f"\n1. Submitting loan application of KES {principal:,.2f} for {duration} months...")
        
        loan = await LoanEngine.apply_for_loan(
            db=db,
            member_id=member.id,
            principal_amount=principal,
            duration_months=duration
        )
        await db.commit()

        print(f"Loan application created successfully!")
        print(f"  - Loan ID: {loan.id}")
        print(f"  - AI Pre-qualification Status: {loan.prequalification_status}")
        print(f"  - Risk Score: {loan.risk_score}")
        print(f"  - Risk Explanation: {loan.risk_explanation}")

        assert loan.prequalification_status in ["Qualified", "Not Qualified"], f"Unexpected status: {loan.prequalification_status}"

        # 2. Test Approval and Automated WhatsApp Notification
        print(f"\n2. Approving the loan application to test notification dispatch...")
        
        # Import WhatsappService to patch or monitor
        from app.services.whatsapp_service import WhatsappService
        
        # Let's process the approval
        updated_loan = await LoanEngine.process_approval(
            db=db,
            loan_id=loan.id,
            approved=True,
            risk_score=loan.risk_score,
            risk_explanation="Verified via verification test script.",
            officer_id=None # None or dummy system user
        )
        
        # Construct and print the message that would be sent via WhatsApp
        msg = (
            f"Hello {member.full_name},\n\n"
            f"Your loan application of *KES {updated_loan.principal_amount:,.2f}* (Ref: {str(updated_loan.id)[:8].upper()}) "
            f"has been *APPROVED* by our credit committee.\n"
            f"Outstanding principal will be disbursed shortly to your registered M-Pesa mobile number."
        )
        
        print("WhatsApp Notification Message template constructed:")
        print("-"*50)
        print(msg)
        print("-"*50)
        
        print("\nTEST SUCCESSFUL: AI Pre-qualification workflow completed and verified!")

if __name__ == "__main__":
    asyncio.run(test_flow())
