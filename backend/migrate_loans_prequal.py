import asyncio
import os
import sys
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory

async def main():
    print("Connecting to database for loans migration...")
    async with async_session_factory() as db:
        try:
            print("Altering loans table to add prequalification_status column...")
            await db.execute(text("ALTER TABLE loans ADD COLUMN IF NOT EXISTS prequalification_status VARCHAR(50);"))
            await db.commit()
            print("Successfully added prequalification_status column to loans table!")
        except Exception as e:
            await db.rollback()
            print(f"Migration failed: {e}")
            sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
