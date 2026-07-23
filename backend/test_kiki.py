import asyncio
import os
import sys
from dotenv import load_dotenv

load_dotenv(override=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from app.core.database import async_session_factory
from app.services.kiki_agent import KikiAgent

async def test_kiki_messages():
    test_phone = "254711000001" # Alice Auma
    
    test_queries = [
        "What is my savings balance?",
        "How much loan am I eligible for?",
        "What is my loan status?",
        "Apply loan 5000 for 3 months",
        "What are the rules for emergency welfare payout?"
    ]
    
    print("=== Testing Kiki AI Agent Functionality ===")
    async with async_session_factory() as db:
        for q in test_queries:
            print(f"\n[USER MESSAGE]: {q}")
            reply = await KikiAgent.process_member_chat(db, test_phone, q)
            print(f"[KIKI RESPONSE]:\n{reply}")
            print("-" * 50)

if __name__ == "__main__":
    asyncio.run(test_kiki_messages())
