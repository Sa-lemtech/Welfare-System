import asyncio
import os
import sys
from sqlalchemy import select

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.models.database_models import Member, MpesaTransaction, Loan, DeviceInstallment

async def main():
    async with async_session_factory() as db:
        # Check members
        q = await db.execute(select(Member))
        members = q.scalars().all()
        print(f"Total members in DB: {len(members)}")
        for m in members:
            print(f"- ID: {m.id}, Name: {m.full_name}, Phone: {m.phone_number}, Status: {m.status}")
            
        # Check loans
        q = await db.execute(select(Loan))
        loans = q.scalars().all()
        print(f"Total loans in DB: {len(loans)}")
        for l in loans:
            print(f"  - Loan ID: {l.id}, Member ID: {l.member_id}, Principal: {l.principal_amount}")
        
        # Check device installments
        q = await db.execute(select(DeviceInstallment))
        devices = q.scalars().all()
        print(f"Total device leases in DB: {len(devices)}")
        for d in devices:
            print(f"  - Device ID: {d.id}, Member ID: {d.member_id}, Type: {d.device_type}")

if __name__ == "__main__":
    asyncio.run(main())
