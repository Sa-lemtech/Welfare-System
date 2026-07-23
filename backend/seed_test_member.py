import asyncio
import os
import sys
from uuid import uuid4
from decimal import Decimal
from datetime import datetime
from sqlalchemy import select

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.models.database_models import Member, MemberKYC, MpesaTransaction
from app.services.ledger_engine import LedgerEngine
from app.schemas.schemas import JournalEntryCreate, LedgerLineCreate

async def seed_test_member():
    target_phone = "254794255915"
    formatted_phone = "+254794255915"
    
    async with async_session_factory() as db:
        try:
            print("Ensuring Chart of Accounts is initialized...")
            await LedgerEngine.initialize_chart_of_accounts(db)
            
            cash_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.CASH_ACCOUNT)
            savings_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.MEMBER_SAVINGS_ACCOUNT)
            
            # Check if member already exists
            stmt = select(Member).where(Member.phone_number.in_([target_phone, formatted_phone]))
            res = await db.execute(stmt)
            existing_member = res.scalars().first()
            
            if existing_member:
                print(f"Updating existing test member: ID={existing_member.id}, Phone={existing_member.phone_number}")
                existing_member.status = "APPROVED"
                existing_member.full_name = "Test Member (254794255915)"
                await db.commit()
                member_obj = existing_member
            else:
                print(f"Creating new test member for phone={target_phone}...")
                member_uuid = uuid4()
                member_obj = Member(
                    id=member_uuid,
                    member_id="SACCO-915",
                    full_name="Test Member (254794255915)",
                    phone_number=target_phone,
                    status="APPROVED"
                )
                db.add(member_obj)
                
                kyc_obj = MemberKYC(
                    id=uuid4(),
                    member_id=member_uuid,
                    national_id="94255915",
                    address="Nairobi, Kenya",
                    verification_status="APPROVED"
                )
                db.add(kyc_obj)
                await db.commit()
                
                # Seed an initial deposit of KES 10,000
                savings_bal = 10000.00
                balanced_entry = JournalEntryCreate(
                    member_id=member_uuid,
                    description="Initial Savings Seed for Test Member",
                    lines=[
                        LedgerLineCreate(account_id=cash_acc.id, debit=Decimal(str(savings_bal)), credit=Decimal("0.00")),
                        LedgerLineCreate(account_id=savings_acc.id, debit=Decimal("0.00"), credit=Decimal(str(savings_bal)))
                    ]
                )
                await LedgerEngine.post_journal_entry(db, balanced_entry)
                
                mpesa = MpesaTransaction(
                    id=uuid4(),
                    member_id=member_uuid,
                    amount=Decimal(str(savings_bal)),
                    phone_number=target_phone,
                    transaction_type="DEPOSIT",
                    mpesa_receipt_number="MPX94255915",
                    status="COMPLETED"
                )
                db.add(mpesa)
                await db.commit()
                print(f"Initial savings balance of KES {savings_bal} seeded for member {target_phone}.")

            print(f"SUCCESS: Test member {target_phone} seeded/updated successfully!")
            print(f"Name: {member_obj.full_name}, Phone: {member_obj.phone_number}, Status: {member_obj.status}")
        except Exception as e:
            await db.rollback()
            print(f"ERROR seeding test member: {e}")
            raise e

if __name__ == "__main__":
    asyncio.run(seed_test_member())
