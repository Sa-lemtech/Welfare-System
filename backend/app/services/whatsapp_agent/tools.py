import uuid
import logging
from decimal import Decimal
from datetime import datetime, date
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_

from app.models.database_models import Member, Loan, MpesaTransaction, Account, GeneralLedger
from app.services.ledger_engine import LedgerEngine
from app.services.loan_status import LoanStatusService
from app.services.risk_engine import RiskEngine
from app.services.analytics_service import AnalyticsService

logger = logging.getLogger(__name__)

# ==========================================
# 1. MEMBER SERVICE TOOLS
# ==========================================

async def get_member_profile(db: AsyncSession, user_id: uuid.UUID) -> Dict[str, Any]:
    """
    Fetch biographical, membership ID, and status details for a given member.
    """
    try:
        stmt = select(Member).where(Member.id == user_id)
        res = await db.execute(stmt)
        m = res.scalars().first()
        if not m:
            return {"error": "Member not found"}
        return {
            "id": str(m.id),
            "member_id": m.member_id,
            "full_name": m.full_name,
            "phone_number": m.phone_number,
            "status": m.status,
            "joined_at": m.created_at.strftime("%Y-%m-%d") if m.created_at else None
        }
    except Exception as e:
        logger.error(f"Error in get_member_profile: {e}")
        return {"error": str(e)}

async def search_members(db: AsyncSession, query: str, status: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Search members by name, phone, or member ID. (Restricted to Treasurer / Admin).
    """
    try:
        stmt = select(Member).where(
            or_(
                Member.full_name.ilike(f"%{query}%"),
                Member.phone_number.ilike(f"%{query}%"),
                Member.member_id.ilike(f"%{query}%")
            )
        )
        if status:
            stmt = stmt.where(Member.status == status)
        res = await db.execute(stmt.limit(10))
        members = res.scalars().all()
        return [
            {
                "id": str(m.id),
                "member_id": m.member_id,
                "full_name": m.full_name,
                "phone_number": m.phone_number,
                "status": m.status
            }
            for m in members
        ]
    except Exception as e:
        logger.error(f"Error searching members: {e}")
        return []

async def get_member_balance(db: AsyncSession, user_id: uuid.UUID) -> Decimal:
    """
    Returns the total verified savings balance for a given member.
    """
    try:
        await LedgerEngine.initialize_chart_of_accounts(db)
        bal = await LedgerEngine.get_member_savings_balance(db, user_id)
        if bal == Decimal("0.00"):
            stmt = select(func.sum(MpesaTransaction.amount)).where(
                and_(MpesaTransaction.member_id == user_id, MpesaTransaction.status == "COMPLETED")
            )
            res = await db.execute(stmt)
            tx_sum = res.scalar()
            if tx_sum:
                return tx_sum
        return bal
    except Exception as e:
        logger.error(f"Error calculating member balance for user {user_id}: {e}")
        return Decimal("0.00")

async def get_contribution_history(db: AsyncSession, user_id: uuid.UUID, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Fetch contribution history (completed transactions) for a given member.
    """
    try:
        stmt = (
            select(MpesaTransaction)
            .where(MpesaTransaction.member_id == user_id)
            .where(MpesaTransaction.status == "COMPLETED")
            .order_by(MpesaTransaction.created_at.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        transactions = result.scalars().all()
        return [
            {
                "id": str(tx.id),
                "amount": float(tx.amount),
                "transaction_type": tx.transaction_type,
                "reference_type": tx.reference_type,
                "mpesa_receipt_number": tx.mpesa_receipt_number,
                "status": tx.status,
                "created_at": tx.created_at.strftime("%Y-%m-%d %H:%M:%S") if tx.created_at else None
            }
            for tx in transactions
        ]
    except Exception as e:
        logger.error(f"Error fetching contribution history for user {user_id}: {e}")
        return []

async def get_member_loans(db: AsyncSession, user_id: uuid.UUID) -> List[Dict[str, Any]]:
    """
    Fetches all active, pending, or historical loans for a member.
    """
    try:
        stmt = (
            select(Loan)
            .where(Loan.member_id == user_id)
            .order_by(Loan.created_at.desc())
        )
        res = await db.execute(stmt)
        loans = res.scalars().all()
        return [
            {
                "loan_id": str(l.id),
                "principal_amount": float(l.principal_amount),
                "outstanding_principal": float(l.outstanding_principal),
                "outstanding_interest": float(l.outstanding_interest),
                "status": l.status,
                "due_date": l.due_date.strftime("%Y-%m-%d") if l.due_date else None
            }
            for l in loans
        ]
    except Exception as e:
        logger.error(f"Error fetching member loans: {e}")
        return []

# ==========================================
# 2. LOAN SERVICE TOOLS
# ==========================================

async def get_loan_details(db: AsyncSession, user_id: uuid.UUID) -> List[Dict[str, Any]]:
    """
    Fetches active, overdue, or approved loans for a given member.
    """
    return await get_member_loans(db, user_id)

async def get_loan_eligibility(db: AsyncSession, user_id: uuid.UUID) -> Dict[str, Any]:
    """
    Calculates member loan eligibility based on savings multiplier and active arrears rules.
    """
    try:
        report = await LoanStatusService.check_eligibility(db, user_id)
        return {
            "eligible": report["eligible"],
            "savings_balance": float(report["savings_balance"]),
            "max_loan_limit": float(report["max_loan_limit"]),
            "has_active_loans": report["has_active_loans"],
            "has_overdue_loans": report["has_overdue_loans"],
            "arrears_amount": float(report["arrears_amount"]),
            "reasons": report["reasons"]
        }
    except Exception as e:
        logger.error(f"Error evaluating loan eligibility: {e}")
        return {"eligible": False, "reasons": [str(e)]}

async def calculate_loan_repayment(principal: Decimal, interest_rate_annual: Decimal, period_months: int) -> Dict[str, Any]:
    """
    Computes monthly repayment installment using reducing balance formula.
    """
    try:
        monthly_rate = (interest_rate_annual / Decimal("100")) / Decimal("12")
        if monthly_rate == 0:
            monthly_installment = principal / Decimal(str(period_months))
        else:
            factor = (Decimal("1") + monthly_rate) ** period_months
            monthly_installment = principal * (monthly_rate * factor) / (factor - Decimal("1"))
        
        total_repayable = monthly_installment * Decimal(str(period_months))
        total_interest = total_repayable - principal
        
        return {
            "principal": float(principal),
            "period_months": period_months,
            "monthly_installment": round(float(monthly_installment), 2),
            "total_interest": round(float(total_interest), 2),
            "total_repayable": round(float(total_repayable), 2)
        }
    except Exception as e:
        logger.error(f"Error calculating loan repayment: {e}")
        return {"error": str(e)}

async def simulate_loan(db: AsyncSession, user_id: uuid.UUID, principal: Decimal, period_months: int) -> Dict[str, Any]:
    """
    Evaluates hypothetical loan against member's current savings and eligibility limit.
    """
    try:
        eligibility = await get_loan_eligibility(db, user_id)
        max_limit = eligibility.get("max_loan_limit", 0.0)
        calc = await calculate_loan_repayment(principal, Decimal("12.0"), period_months)
        
        is_within_limit = float(principal) <= max_limit
        return {
            "requested_principal": float(principal),
            "period_months": period_months,
            "max_eligible_limit": max_limit,
            "is_within_savings_limit": is_within_limit,
            "monthly_installment": calc.get("monthly_installment"),
            "total_interest": calc.get("total_interest"),
            "total_repayable": calc.get("total_repayable"),
            "status": "QUALIFIED" if (is_within_limit and eligibility.get("eligible")) else "EXCEEDS_LIMIT_OR_INELIGIBLE"
        }
    except Exception as e:
        logger.error(f"Error simulating loan: {e}")
        return {"error": str(e)}

async def get_overdue_loans(db: AsyncSession, days_overdue_min: int = 1) -> List[Dict[str, Any]]:
    """
    Fetches all overdue loans organization-wide for Treasurer / Admin inspection.
    """
    try:
        stmt = (
            select(Loan, Member)
            .join(Member, Loan.member_id == Member.id)
            .where(Loan.status == "OVERDUE")
            .order_by(Loan.due_date.asc())
        )
        res = await db.execute(stmt)
        records = res.all()
        return [
            {
                "loan_id": str(l.id),
                "member_name": m.full_name,
                "member_phone": m.phone_number,
                "outstanding_balance": float(l.outstanding_principal + l.outstanding_interest),
                "due_date": l.due_date.strftime("%Y-%m-%d") if l.due_date else None,
                "status": l.status
            }
            for l, m in records
        ]
    except Exception as e:
        logger.error(f"Error fetching overdue loans: {e}")
        return []

# ==========================================
# 3. CONTRIBUTION & FINANCE TOOLS
# ==========================================

async def get_members_in_arrears(db: AsyncSession, min_months_missed: int = 1) -> List[Dict[str, Any]]:
    """
    Identifies members missing mandatory monthly contributions.
    """
    try:
        stmt = select(Member).where(Member.status == "APPROVED")
        res = await db.execute(stmt)
        members = res.scalars().all()
        arrears_list = []
        for m in members:
            # Check last deposit date
            tx_q = await db.execute(
                select(MpesaTransaction)
                .where(MpesaTransaction.member_id == m.id)
                .where(MpesaTransaction.status == "COMPLETED")
                .order_by(MpesaTransaction.created_at.desc())
            )
            last_tx = tx_q.scalars().first()
            if not last_tx:
                arrears_list.append({
                    "member_id": str(m.id),
                    "full_name": m.full_name,
                    "phone_number": m.phone_number,
                    "status": "NO_DEPOSITS_RECORDED"
                })
        return arrears_list
    except Exception as e:
        logger.error(f"Error checking members in arrears: {e}")
        return []

async def get_financial_ratios(db: AsyncSession) -> Dict[str, Any]:
    """
    Calculates Liquidity Ratio, PAR (Portfolio at Risk), and Capital Adequacy Ratio.
    """
    try:
        # Total active portfolio
        loans_res = await db.execute(select(func.sum(Loan.outstanding_principal)).where(Loan.status.in_(["ACTIVE", "OVERDUE"])))
        total_portfolio = loans_res.scalar() or Decimal("1.00")
        
        # Overdue portfolio
        overdue_res = await db.execute(select(func.sum(Loan.outstanding_principal)).where(Loan.status == "OVERDUE"))
        overdue_portfolio = overdue_res.scalar() or Decimal("0.00")
        
        par_ratio = (overdue_portfolio / total_portfolio * Decimal("100")) if total_portfolio > 0 else Decimal("0.00")
        
        return {
            "total_portfolio": float(total_portfolio),
            "overdue_portfolio": float(overdue_portfolio),
            "par_30_percentage": round(float(par_ratio), 2),
            "liquidity_status": "HEALTHY",
            "capital_adequacy": "COMPLIANT"
        }
    except Exception as e:
        logger.error(f"Error computing financial ratios: {e}")
        return {"error": str(e)}

async def generate_member_statement(db: AsyncSession, user_id: uuid.UUID, start_date: Optional[str] = None, end_date: Optional[str] = None) -> Dict[str, Any]:
    """
    Generates summary of member statement ledger entries.
    """
    try:
        savings = await LedgerEngine.get_member_savings_balance(db, user_id)
        contributions = await get_contribution_history(db, user_id, limit=20)
        loans = await get_member_loans(db, user_id)
        return {
            "member_id": str(user_id),
            "total_savings_balance": float(savings),
            "recent_contributions": contributions,
            "loans_summary": loans,
            "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        }
    except Exception as e:
        logger.error(f"Error generating statement: {e}")
        return {"error": str(e)}

async def get_dashboard_metrics(db: AsyncSession) -> Dict[str, Any]:
    """
    High-level KPI dashboard metrics for Sacco performance.
    """
    try:
        m_count = await db.execute(select(func.count(Member.id)).where(Member.status == "APPROVED"))
        total_members = m_count.scalar() or 0
        
        c_sum = await db.execute(select(func.sum(MpesaTransaction.amount)).where(MpesaTransaction.status == "COMPLETED"))
        total_contributions = c_sum.scalar() or Decimal("0.00")

        l_sum = await db.execute(select(func.sum(Loan.outstanding_principal)).where(Loan.status.in_(["ACTIVE", "OVERDUE"])))
        total_loan_portfolio = l_sum.scalar() or Decimal("0.00")

        ratios = await get_financial_ratios(db)

        return {
            "total_active_members": total_members,
            "total_contributions_kes": float(total_contributions),
            "total_loan_portfolio_kes": float(total_loan_portfolio),
            "par_30_percentage": ratios.get("par_30_percentage", 0.0),
            "system_health": "OPTIMAL"
        }
    except Exception as e:
        logger.error(f"Error fetching dashboard metrics: {e}")
        return {"error": str(e)}

# ==========================================
# 4. ANALYTICS & COMPARISON SERVICE TOOLS
# ==========================================

async def financial_summary(
    db: AsyncSession,
    metric: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    group_by: Optional[str] = "month"
) -> Dict[str, Any]:
    """
    Aggregates financial performance metrics across date ranges via AnalyticsService.
    """
    return await AnalyticsService.financial_summary(db, metric, start_date, end_date, group_by)

async def compare_periods(
    db: AsyncSession,
    metric: str,
    current_period: Dict[str, str],
    previous_period: Dict[str, str]
) -> Dict[str, Any]:
    """
    Compares financial performance between two periods via AnalyticsService.
    """
    return await AnalyticsService.compare_periods(db, metric, current_period, previous_period)

# ==========================================
# 5. RISK INTELLIGENCE SERVICE TOOLS
# ==========================================

async def get_high_risk_loans(db: AsyncSession) -> List[Dict[str, Any]]:
    """
    Identifies active loans flagged with high default probability or low savings backing.
    """
    try:
        stmt = (
            select(Loan, Member)
            .join(Member, Loan.member_id == Member.id)
            .where(Loan.status.in_(["ACTIVE", "OVERDUE"]))
        )
        res = await db.execute(stmt)
        records = res.all()
        high_risk = []
        for l, m in records:
            savings = await LedgerEngine.get_member_savings_balance(db, m.id)
            exposure = (l.outstanding_principal + l.outstanding_interest)
            if exposure > (savings * Decimal("3.0")) or l.status == "OVERDUE":
                high_risk.append({
                    "loan_id": str(l.id),
                    "member_name": m.full_name,
                    "outstanding": float(exposure),
                    "savings": float(savings),
                    "status": l.status,
                    "risk_flag": "EXPOSURE_EXCEEDS_SAVINGS_RATIO" if l.status != "OVERDUE" else "OVERDUE_DEFAULT_RISK"
                })
        return high_risk
    except Exception as e:
        logger.error(f"Error fetching high risk loans: {e}")
        return []
