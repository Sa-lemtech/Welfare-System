import pytest
import asyncio
from decimal import Decimal
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.database import Base
from app.models.database_models import Member, Loan, Account, JournalEntry, GeneralLedger
from app.services.ledger_engine import LedgerEngine
from app.services.loan_engine import LoanEngine
from app.services.risk_engine import RiskEngine

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest.fixture
async def async_db():
    """
    Sets up an in-memory SQLite database for testing async services.
    """
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    async with async_session() as session:
        # Enable pgvector mock since SQLite doesn't support vector types natively,
        # but our tests won't trigger RAG vector queries directly.
        await LedgerEngine.initialize_chart_of_accounts(session)
        yield session
        await session.rollback()
        
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.mark.asyncio
async def test_ledger_double_entry_balance(async_db):
    """
    Tests that the posting engine successfully saves balanced entries
    and raises exceptions for unbalanced ledger rows.
    """
    cash_acc = await LedgerEngine.get_account_by_code(async_db, LedgerEngine.CASH_ACCOUNT)
    savings_acc = await LedgerEngine.get_account_by_code(async_db, LedgerEngine.MEMBER_SAVINGS_ACCOUNT)
    member_id = uuid4()
    
    # 1. Balanced: Debit 1000, Credit 1000
    from app.schemas.schemas import JournalEntryCreate, LedgerLineCreate
    balanced_entry = JournalEntryCreate(
        member_id=member_id,
        description="Balanced Deposit",
        lines=[
            LedgerLineCreate(account_id=cash_acc.id, debit=Decimal("1000.00"), credit=Decimal("0.00")),
            LedgerLineCreate(account_id=savings_acc.id, debit=Decimal("0.00"), credit=Decimal("1000.00"))
        ]
    )
    
    journal = await LedgerEngine.post_journal_entry(async_db, balanced_entry)
    assert journal.id is not None
    await async_db.refresh(journal, ["lines"])
    assert len(journal.lines) == 2
    
    # 2. Unbalanced: Debit 1000, Credit 500 (Expect failure)
    from pydantic_core import ValidationError
    with pytest.raises(ValidationError, match="Debits.*and Credits.*must balance"):
        JournalEntryCreate(
            member_id=member_id,
            description="Unbalanced Deposit",
            lines=[
                LedgerLineCreate(account_id=cash_acc.id, debit=Decimal("1000.00"), credit=Decimal("0.00")),
                LedgerLineCreate(account_id=savings_acc.id, debit=Decimal("0.00"), credit=Decimal("500.00"))
            ]
        )

@pytest.mark.asyncio
async def test_savings_balance_query(async_db):
    """
    Tests that member savings are correctly accumulated from double entry lines.
    """
    member = Member(id=uuid4(), full_name="Test Borrower", phone_number="+254700000000", status="APPROVED")
    async_db.add(member)
    await async_db.flush()
    
    # Post first deposit KES 5000
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("5000.00"), uuid4())
    # Post second deposit KES 3000
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("3000.00"), uuid4())
    
    bal = await LedgerEngine.get_member_savings_balance(async_db, member.id)
    assert bal == Decimal("8000.00")

@pytest.mark.asyncio
async def test_loan_eligibility_limits(async_db):
    """
    Tests that a member cannot borrow more than 3x their accumulated savings.
    """
    member = Member(id=uuid4(), full_name="Test Borrower", phone_number="+254700000000", status="APPROVED")
    async_db.add(member)
    await async_db.flush()
    
    # Save KES 10,000 (Limit is KES 30,000)
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("10000.00"), uuid4())
    
    # 1. Apply for KES 25,000 (Approved)
    loan = await LoanEngine.apply_for_loan(async_db, member.id, Decimal("25000.00"), 6)
    assert loan.status == "PENDING"
    
    # 2. Apply for KES 40,000 (Should raise error)
    with pytest.raises(ValueError, match="exceeds eligibility limit"):
        await LoanEngine.apply_for_loan(async_db, member.id, Decimal("40000.00"), 6)

@pytest.mark.asyncio
async def test_loan_repayment_splits(async_db):
    """
    Tests that loan payments are allocated to interest first, principal second, and
    surplus sent to savings deposits.
    """
    member = Member(id=uuid4(), full_name="Test Borrower", phone_number="+254700000000", status="APPROVED")
    async_db.add(member)
    await async_db.flush()
    
    # Savings: 20k -> Max Loan eligibility: 60k
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("20000.00"), uuid4())
    
    # Apply and disburse a 10k loan for 5 months
    # Flat monthly interest is 1% -> Total interest = 10000 * 0.01 * 5 = 500
    loan = await LoanEngine.apply_for_loan(async_db, member.id, Decimal("10000.00"), 5)
    
    # Approve and disburse
    officer_id = uuid4()
    await LoanEngine.process_approval(async_db, loan.id, True, "LOW", "Clean profile", officer_id)
    await LoanEngine.disburse_loan(async_db, loan.id, officer_id)
    
    # Outstanding balances: principal = 10000, interest = 500
    # Process payment of KES 3,000
    # Interest Paid = 500
    # Principal Paid = 2500
    repay = await LoanEngine.apply_repayment(async_db, loan.id, Decimal("3000.00"), "MPESA-REC-1")
    
    assert repay.interest_portion == Decimal("500.00")
    assert repay.principal_portion == Decimal("2500.00")
    assert loan.outstanding_principal == Decimal("7500.00")
    assert loan.outstanding_interest == Decimal("0.00")
    
    # Verify remaining ledger accounts
    loan_ledger_bal = await LedgerEngine.get_member_outstanding_loan_balance(async_db, member.id)
    assert loan_ledger_bal == Decimal("7500.00")

@pytest.mark.asyncio
async def test_risk_scoring_engine(async_db):
    """
    Tests the Risk Scoring categorizations.
    """
    member = Member(id=uuid4(), full_name="John Risk Test", phone_number="+254711111111", status="APPROVED", created_at=datetime.utcnow() - timedelta(days=100))
    async_db.add(member)
    await async_db.flush()
    
    # Older member, but zero savings -> expect MEDIUM/HIGH
    score, explanation = await RiskEngine.evaluate_member_risk(async_db, member.id, Decimal("5000.00"))
    assert score in ["MEDIUM", "HIGH"]
    
    # Add savings
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("10000.00"), uuid4())
    # Add monthly deposits
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("2000.00"), uuid4())
    await LedgerEngine.post_contribution(async_db, member.id, Decimal("2000.00"), uuid4())
    
    # Good savings, regular deposits, established duration -> LOW risk
    score, explanation = await RiskEngine.evaluate_member_risk(async_db, member.id, Decimal("5000.00"))
    assert score == "LOW"
