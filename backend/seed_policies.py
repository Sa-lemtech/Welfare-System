import asyncio
import os
import sys
from uuid import uuid4
from dotenv import load_dotenv

load_dotenv(override=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.database import async_session_factory
from app.models.database_models import PolicyDocument
from app.services.kiki_agent import KikiAgent

SAMPLE_POLICIES = [
    {
        "title": "Emergency Welfare Payout Policy",
        "content": "Emergency welfare payouts are available for medical emergencies, bereavement, and natural disasters. Members in good standing for at least 3 months can apply for an emergency grant of up to KES 20,000 with proof of documentation.",
        "chunk_index": 0
    },
    {
        "title": "Loan Repayment & Interest Policy",
        "content": "All Welfare SACCO loans carry a flat 1% monthly interest rate. Maximum repayment duration is 12 months for emergency loans and 36 months for development loans. Late payments incur a 2% monthly penalty fee on arrears.",
        "chunk_index": 1
    },
    {
        "title": "Savings & Contribution Rules",
        "content": "Every SACCO member is required to contribute a minimum of KES 1,000 monthly to their welfare savings account. Savings act as collateral for loan applications, allowing loans up to 3 times total savings.",
        "chunk_index": 2
    }
]

async def seed_policies():
    print("Seeding Policy Documents for Kiki RAG...")
    async with async_session_factory() as db:
        for p in SAMPLE_POLICIES:
            emb = await KikiAgent.get_embedding(p["content"])
            doc = PolicyDocument(
                id=uuid4(),
                title=p["title"],
                content=p["content"],
                embedding=emb,
                chunk_index=p["chunk_index"]
            )
            db.add(doc)
            print(f"Added policy: {p['title']}")
        await db.commit()
    print("Policy documents successfully seeded!")

if __name__ == "__main__":
    asyncio.run(seed_policies())
