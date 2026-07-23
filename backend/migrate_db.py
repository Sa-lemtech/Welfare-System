import asyncio
import os
import sys
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory

async def main():
    print("Connecting to database for migration...")
    async with async_session_factory() as db:
        try:
            print("Altering members table to add member_id column...")
            await db.execute(text("ALTER TABLE members ADD COLUMN IF NOT EXISTS member_id VARCHAR(50) UNIQUE;"))
            await db.commit()
            print("Successfully added member_id column to members table!")
        except Exception as e:
            await db.rollback()
            print(f"Migration failed: {e}")
            sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
