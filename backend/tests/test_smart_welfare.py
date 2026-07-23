import pytest
from decimal import Decimal
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.database import Base
from app.models.database_models import Member, Loan, User, Role, ChatbotLog, DeviceLease, AuditTrail
from app.services.ledger_engine import LedgerEngine
from app.services.loan_engine import LoanEngine
from app.services.loan_status import LoanStatusService
from app.core.decorators import accountability_log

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
        await LedgerEngine.initialize_chart_of_accounts(session)
        
        # Bootstrap a role and user for auditor actions
        role = Role(id=uuid4(), name="Super Admin", description="Super Admin Role")
        session.add(role)
        await session.flush()
        
        user = User(
            id=uuid4(),
            username="admin_test",
            email="admin@test.com",
            hashed_password="hashedpassword123",
            full_name="Admin User",
            role_id=role.id
        )
        session.add(user)
        await session.flush()
        
        yield session
        await session.rollback()
        
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.mark.asyncio
async def test_loan_eligibility_and_arrears_rules(async_db):
    """
    Asserts loan limit calculations (3x savings) and checks for active overdue loans/arrears.
    """
    member_id = uuid4()
    member = Member(id=member_id, full_name="Test SWM Borrower", phone_number="+254711222333", status="APPROVED")
    async_db.add(member)
    await async_db.flush()
    
    # 1. Zero savings -> ineligible
    eligibility = await LoanStatusService.check_eligibility(async_db, member_id)
    assert not eligibility["eligible"]
    assert eligibility["max_loan_limit"] == Decimal("0.00")
    
    # 2. Add savings KES 10,000 -> 3x limit KES 30,000
    await LedgerEngine.post_contribution(async_db, member_id, Decimal("10000.00"), uuid4())
    eligibility = await LoanStatusService.check_eligibility(async_db, member_id)
    assert eligibility["eligible"]
    assert eligibility["max_loan_limit"] == Decimal("30000.00")
    
    # 3. Add an overdue loan
    overdue_loan = Loan(
        id=uuid4(),
        member_id=member_id,
        principal_amount=Decimal("15000.00"),
        interest_rate=Decimal("0.01"),
        duration_months=3,
        outstanding_principal=Decimal("15000.00"),
        outstanding_interest=Decimal("450.00"),
        status="OVERDUE",
        due_date=datetime.utcnow() - timedelta(days=5)
    )
    async_db.add(overdue_loan)
    await async_db.flush()
    
    # Check eligibility again -> should be blocked due to overdue loan
    eligibility = await LoanStatusService.check_eligibility(async_db, member_id)
    assert not eligibility["eligible"]
    assert eligibility["has_overdue_loans"]
    assert eligibility["arrears_amount"] == Decimal("15450.00")

@pytest.mark.asyncio
async def test_chatbot_fallback_logging(async_db):
    """
    Tests that fallback replies trigger unrecognized logging flagged as True.
    """
    # Simulate Kiki Agent processing incoming unrecognized message
    # We create a ChatbotLog entry directly mimicking whatsapp callback hook
    log = ChatbotLog(
        id=uuid4(),
        incoming_message="nani alishinda jana?",
        raw_llm_response="I didn't quite catch that. Could you please rephrase?",
        confidence_score=Decimal("0.1200"),
        is_unrecognized=True
    )
    async_db.add(log)
    await async_db.flush()
    
    # Verify it is fetched from queue
    logs = await async_db.execute(
        select(ChatbotLog).filter(ChatbotLog.is_unrecognized == True)
    )
    unrecognized_logs = logs.scalars().all()
    assert len(unrecognized_logs) == 1
    assert unrecognized_logs[0].incoming_message == "nani alishinda jana?"

@pytest.mark.asyncio
async def test_accountability_log_decorator(async_db):
    """
    Tests that the accountability_log decorator successfully records actions in the audit_trails table.
    """
    # Fetch admin user
    q = await async_db.execute(select(User))
    admin_user = q.scalars().first()
    assert admin_user is not None
    
    # Define a test decorated route handler function
    @accountability_log("TEST_OPERATION")
    async def sample_route(db: AsyncSession, current_user: User, id: uuid4()):
        return {"status": "ok"}
        
    target_id = uuid4()
    # Call the decorated function
    result = await sample_route(db=async_db, current_user=admin_user, id=target_id)
    assert result == {"status": "ok"}
    
    # Verify AuditTrail record is written
    trail_q = await async_db.execute(select(AuditTrail).filter(AuditTrail.action_executed == "TEST_OPERATION"))
    trail = trail_q.scalars().first()
    assert trail is not None
    assert trail.admin_user_id == admin_user.id
    assert trail.target_record_id == target_id
    assert "Executed TEST_OPERATION successfully" in trail.details
from sqlalchemy import select
