import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.models.database_models import Member
from sqlalchemy import select

async def main():
    async with async_session_factory() as db:
        r = await db.execute(select(Member))
        members = r.scalars().all()
        print(f"Total members: {len(members)}")
        for m in members[:5]:
            print(f"- {m.full_name}: '{m.phone_number}'")

if __name__ == "__main__":
    asyncio.run(main())
