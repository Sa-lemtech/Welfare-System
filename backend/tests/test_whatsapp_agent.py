import pytest
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch, AsyncMock
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.database import Base
from app.models.database_models import Member, MpesaTransaction, ChatbotLog, User, Role, AuditLog
from app.services.whatsapp_agent.agent import KikiAgent
from app.services.whatsapp_agent.security_rbac import SecurityRBACInterceptor, SecurityContext, RoleEnum, ToolCategory
from app.services.whatsapp_agent.tools import get_member_balance, get_contribution_history
from app.services.analytics_service import AnalyticsService
from app.services.whatsapp_agent.tool_registry import ToolRegistry

import pytest_asyncio

DATABASE_URL = "sqlite+aiosqlite:///:memory:"

@pytest_asyncio.fixture
async def test_db():
    engine = create_async_engine(DATABASE_URL, echo=False)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    async with session_factory() as session:
        yield session
        await session.rollback()
        
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.mark.asyncio
async def test_format_time():
    utc_time = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)
    nairobi_time = KikiAgent.format_time(utc_time)
    assert nairobi_time.hour == 15
    assert nairobi_time.minute == 0

@pytest.mark.asyncio
async def test_authenticate_user(test_db):
    member_id = uuid4()
    member = Member(
        id=member_id,
        full_name="Jane Doe",
        phone_number="+254700000000",
        status="APPROVED"
    )
    test_db.add(member)
    await test_db.commit()
    
    auth_member = await KikiAgent.authenticate_user(test_db, "+254700000000")
    assert auth_member is not None
    assert auth_member.id == member_id
    assert auth_member.full_name == "Jane Doe"

@pytest.mark.asyncio
async def test_get_member_balance(test_db):
    member_id = uuid4()
    member = Member(id=member_id, full_name="Jane Doe", phone_number="+254700000000", status="APPROVED")
    test_db.add(member)
    
    tx1 = MpesaTransaction(
        id=uuid4(),
        member_id=member_id,
        amount=Decimal("1500.00"),
        phone_number="+254700000000",
        status="COMPLETED",
        transaction_type="STK_PUSH",
        merchant_request_id="req1",
        checkout_request_id="ch1"
    )
    tx2 = MpesaTransaction(
        id=uuid4(),
        member_id=member_id,
        amount=Decimal("3000.00"),
        phone_number="+254700000000",
        status="COMPLETED",
        transaction_type="STK_PUSH",
        merchant_request_id="req2",
        checkout_request_id="ch2"
    )
    test_db.add_all([tx1, tx2])
    await test_db.commit()
    
    balance = await get_member_balance(test_db, member_id)
    assert balance == Decimal("4500.00")

@pytest.mark.asyncio
async def test_security_rbac_interceptor(test_db):
    caller_id = uuid4()
    target_id = uuid4()
    
    # 1. MEMBER Role Scope Overriding
    ctx_member = SecurityContext(user_id=None, member_id=caller_id, phone_number="+254700000000", role=RoleEnum.MEMBER)
    scoped_params = SecurityRBACInterceptor.sanitize_and_scope_params(ctx_member, "getMemberProfile", {"member_id": str(target_id)})
    
    # Target ID must be overwritten to caller's own ID
    assert scoped_params["member_id"] == str(caller_id)
    
    # Restricted functions check for MEMBER
    is_allowed = SecurityRBACInterceptor.is_authorized(ctx_member, "getOverdueLoans", ToolCategory.LOAN_SERVICE)
    assert is_allowed is False

    # 2. TREASURER Role Authorization
    ctx_treasurer = SecurityContext(user_id=uuid4(), member_id=caller_id, phone_number="+254700000001", role=RoleEnum.TREASURER)
    is_treasurer_allowed = SecurityRBACInterceptor.is_authorized(ctx_treasurer, "getOverdueLoans", ToolCategory.LOAN_SERVICE)
    assert is_treasurer_allowed is True

@pytest.mark.asyncio
async def test_dual_brain_intent_classifier():
    # Transactional / financial queries -> Brain 1
    assert KikiAgent.is_financial_or_transactional_query("What is my savings balance?") is True
    assert KikiAgent.is_financial_or_transactional_query("Nionyeshe salio la mkopo wangu") is True
    assert KikiAgent.is_financial_or_transactional_query("Compare June and July contributions") is True

    # General policy / constitutional queries -> Brain 2
    assert KikiAgent.is_financial_or_transactional_query("What is the penalty for late monthly meetings according to Sacco bylaws?") is False
    assert KikiAgent.is_financial_or_transactional_query("How do I update my next of kin details in the constitution?") is False

@pytest.mark.asyncio
async def test_analytics_service_summary_and_compare(test_db):
    # Seed transactions
    m_id = uuid4()
    member = Member(id=m_id, full_name="Analytics User", phone_number="+254711111111", status="APPROVED")
    test_db.add(member)
    
    tx = MpesaTransaction(
        id=uuid4(),
        member_id=m_id,
        amount=Decimal("10000.00"),
        phone_number="+254711111111",
        status="COMPLETED",
        transaction_type="STK_PUSH",
        merchant_request_id="req_an1",
        checkout_request_id="ch_an1"
    )
    test_db.add(tx)
    await test_db.commit()

    # Test financialSummary
    summary = await AnalyticsService.financial_summary(test_db, metric="contributions")
    assert summary["metric"] == "contributions"
    assert summary["total_collected"] == 10000.00

    # Test comparePeriods
    curr = {"start_date": "2026-07-01", "end_date": "2026-07-31"}
    prev = {"start_date": "2026-06-01", "end_date": "2026-06-30"}
    comp = await AnalyticsService.compare_periods(test_db, metric="contributions", current_period=curr, previous_period=prev)
    assert comp["metric"] == "contributions"
    assert comp["current_val"] == 10000.00

@pytest.mark.asyncio
async def test_openapi_tool_registry():
    declarations = ToolRegistry.get_openapi_declarations()
    assert len(declarations) >= 10
    
    openai_tools = ToolRegistry.get_openai_tools()
    assert len(openai_tools) == len(declarations)
    assert openai_tools[0]["type"] == "function"

    gemini_tools = ToolRegistry.get_gemini_tools()
    assert len(gemini_tools) == 1
    assert "function_declarations" in gemini_tools[0]

@pytest.mark.asyncio
async def test_audit_trail_logging(test_db):
    user_id = uuid4()
    member_id = uuid4()
    ctx = SecurityContext(user_id=user_id, member_id=member_id, phone_number="+254700000000", role=RoleEnum.MEMBER)
    
    await SecurityRBACInterceptor.log_audit_trail(
        test_db,
        context=ctx,
        intent="TEST_INTENT",
        tool_name="getMemberBalance",
        params={"test_param": "val"},
        execution_time_ms=15
    )
    
    logs = (await test_db.execute(Base.metadata.tables["audit_logs"].select())).all()
    assert len(logs) > 0
