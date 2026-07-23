import asyncio
import os
import sys
import pandas as pd
from uuid import uuid4
from decimal import Decimal
from datetime import datetime, timedelta
from sqlalchemy import delete

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.models.database_models import Member, MemberKYC, AIConversation, MpesaTransaction, Loan, DeviceInstallment
from app.services.ledger_engine import LedgerEngine
from app.schemas.schemas import JournalEntryCreate, LedgerLineCreate

async def main():
    csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data_to_feed", "sacco_members.csv")
    if not os.path.exists(csv_path):
        print(f"Error: CSV file not found at {csv_path}")
        sys.exit(1)
        
    df = pd.read_csv(csv_path)
    
    async with async_session_factory() as db:
        try:
            print("Initializing Chart of Accounts in ledger...")
            await LedgerEngine.initialize_chart_of_accounts(db)
            
            cash_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.CASH_ACCOUNT)
            savings_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.MEMBER_SAVINGS_ACCOUNT)
            
            print("Cleaning up existing member records from database...")
            # Delete dependent tables first to avoid foreign key constraint violations
            await db.execute(delete(AIConversation))
            await db.execute(delete(MpesaTransaction))
            await db.execute(delete(Loan))
            await db.execute(delete(DeviceInstallment))
            await db.execute(delete(MemberKYC))
            await db.execute(delete(Member))
            await db.commit()
            print("Cleanup of old member records successful.")
            
            print(f"Seeding {len(df)} members from CSV with ledger posting...")
            for idx, row in df.iterrows():
                member_uuid = uuid4()
                phone = str(row["phone_number"]).strip().replace("+", "")
                savings_bal = float(row["savings_balance_kes"])
                loan_bal = float(row["loan_balance_kes"])
                tx_date = datetime.strptime(str(row["last_transaction_date"]), "%Y-%m-%d")
                
                # 1. Create Member
                member = Member(
                    id=member_uuid,
                    member_id=str(row["member_id"]),
                    full_name=str(row["full_name"]),
                    phone_number=phone,
                    status="APPROVED"
                )
                db.add(member)
                
                # 2. Create Member KYC
                kyc = MemberKYC(
                    id=uuid4(),
                    member_id=member_uuid,
                    national_id=str(10000000 + idx + 1),
                    address="Nairobi, Kenya",
                    verification_status="APPROVED"
                )
                db.add(kyc)
                
                # 3. Seed Savings in Ledger
                if savings_bal > 0:
                    balanced_entry = JournalEntryCreate(
                        member_id=member_uuid,
                        description="Initial Savings Balance Seed",
                        lines=[
                            LedgerLineCreate(account_id=cash_acc.id, debit=Decimal(str(savings_bal)), credit=Decimal("0.00")),
                            LedgerLineCreate(account_id=savings_acc.id, debit=Decimal("0.00"), credit=Decimal(str(savings_bal)))
                        ]
                    )
                    await LedgerEngine.post_journal_entry(db, balanced_entry)
                    
                    # Also create completed deposit transaction for historical logs
                    mpesa = MpesaTransaction(
                        id=uuid4(),
                        member_id=member_uuid,
                        amount=Decimal(str(savings_bal)),
                        phone_number=phone,
                        transaction_type="DEPOSIT",
                        reference_type="SAVINGS_DEPOSIT",
                        merchant_request_id=f"MRQ-{idx:05d}-{uuid4().hex[:6]}",
                        checkout_request_id=f"CHQ-{idx:05d}-{uuid4().hex[:6]}",
                        mpesa_receipt_number=f"MPX{idx:05d}S",
                        status="COMPLETED",
                        created_at=tx_date
                    )
                    db.add(mpesa)
                
                # 4. Seed Outstanding Loan if active
                if loan_bal > 0:
                    loan = Loan(
                        id=uuid4(),
                        member_id=member_uuid,
                        principal_amount=Decimal(str(loan_bal)),
                        interest_rate=Decimal("0.0100"),
                        duration_months=6,
                        outstanding_principal=Decimal(str(loan_bal)),
                        outstanding_interest=Decimal("0.00"),
                        status="ACTIVE",
                        prequalification_status="Qualified",
                        risk_score="LOW",
                        risk_explanation="Initial outstanding loan balance seed.",
                        due_date=tx_date + timedelta(days=30),
                        applied_at=tx_date - timedelta(days=5)
                    )
                    db.add(loan)
                
            await db.commit()
            print("Postgres database member seeding and ledger balances completed successfully!")
            
        except Exception as e:
            await db.rollback()
            print(f"Error during database seeding: {e}")
            sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
