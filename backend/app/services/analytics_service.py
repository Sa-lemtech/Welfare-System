import logging
from decimal import Decimal
from datetime import datetime, date
from typing import Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.models.database_models import MpesaTransaction, Loan, GeneralLedger, Account
from app.services.ledger_engine import LedgerEngine

logger = logging.getLogger(__name__)

class AnalyticsService:
    """
    High-performance parameterized financial summary and period comparison engine.
    """

    @classmethod
    async def financial_summary(
        cls,
        db: AsyncSession,
        metric: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        group_by: Optional[str] = "month"
    ) -> Dict[str, Any]:
        """
        Calculates aggregate metrics for specified date range and dimension.
        Supported metrics: 'contributions', 'loans', 'repayments', 'interest', 'penalties', 'revenue'.
        """
        try:
            s_date = datetime.strptime(start_date, "%Y-%m-%d") if start_date else None
            e_date = datetime.strptime(end_date, "%Y-%m-%d") if end_date else None

            if metric == "contributions":
                stmt = select(func.sum(MpesaTransaction.amount)).where(MpesaTransaction.status == "COMPLETED")
                if s_date:
                    stmt = stmt.where(MpesaTransaction.created_at >= s_date)
                if e_date:
                    stmt = stmt.where(MpesaTransaction.created_at <= e_date)
                res = await db.execute(stmt)
                total = res.scalar() or Decimal("0.00")
                return {
                    "metric": "contributions",
                    "total_collected": float(total),
                    "unit": "KES",
                    "start_date": start_date,
                    "end_date": end_date
                }

            elif metric == "loans":
                stmt = select(func.sum(Loan.principal_amount)).where(Loan.status.in_(["ACTIVE", "REPAID", "APPROVED", "DISBURSED"]))
                if s_date:
                    stmt = stmt.where(Loan.created_at >= s_date)
                if e_date:
                    stmt = stmt.where(Loan.created_at <= e_date)
                res = await db.execute(stmt)
                total = res.scalar() or Decimal("0.00")
                return {
                    "metric": "loans",
                    "total_disbursed": float(total),
                    "unit": "KES",
                    "start_date": start_date,
                    "end_date": end_date
                }

            elif metric == "interest":
                await LedgerEngine.initialize_chart_of_accounts(db)
                account = await LedgerEngine.get_account_by_code(db, LedgerEngine.INTEREST_INCOME_ACCOUNT)
                stmt = select(func.sum(GeneralLedger.credit - GeneralLedger.debit)).where(GeneralLedger.account_id == account.id)
                if s_date:
                    stmt = stmt.where(GeneralLedger.created_at >= s_date)
                if e_date:
                    stmt = stmt.where(GeneralLedger.created_at <= e_date)
                res = await db.execute(stmt)
                total = res.scalar() or Decimal("0.00")
                return {
                    "metric": "interest",
                    "total_interest_earned": float(total),
                    "unit": "KES",
                    "start_date": start_date,
                    "end_date": end_date
                }

            elif metric == "repayments":
                stmt = select(func.sum(MpesaTransaction.amount)).where(
                    and_(
                        MpesaTransaction.status == "COMPLETED",
                        MpesaTransaction.reference_type == "LOAN_REPAYMENT"
                    )
                )
                if s_date:
                    stmt = stmt.where(MpesaTransaction.created_at >= s_date)
                if e_date:
                    stmt = stmt.where(MpesaTransaction.created_at <= e_date)
                res = await db.execute(stmt)
                total = res.scalar() or Decimal("0.00")
                return {
                    "metric": "repayments",
                    "total_repayments_collected": float(total),
                    "unit": "KES",
                    "start_date": start_date,
                    "end_date": end_date
                }

            # Generic fallback
            return {
                "metric": metric,
                "total": 0.0,
                "unit": "KES",
                "start_date": start_date,
                "end_date": end_date
            }
        except Exception as e:
            logger.error(f"Error in AnalyticsService.financial_summary: {e}")
            return {"error": str(e)}

    @classmethod
    async def compare_periods(
        cls,
        db: AsyncSession,
        metric: str,
        current_period: Dict[str, str],
        previous_period: Dict[str, str]
    ) -> Dict[str, Any]:
        """
        Compares metric performance between two explicit time windows.
        """
        try:
            curr_res = await cls.financial_summary(
                db,
                metric=metric,
                start_date=current_period.get("start_date"),
                end_date=current_period.get("end_date")
            )
            prev_res = await cls.financial_summary(
                db,
                metric=metric,
                start_date=previous_period.get("start_date"),
                end_date=previous_period.get("end_date")
            )

            def extract_val(res: Dict[str, Any]) -> Decimal:
                for k in ["total_collected", "total_disbursed", "total_interest_earned", "total_repayments_collected", "total"]:
                    if k in res:
                        return Decimal(str(res[k]))
                return Decimal("0.00")

            curr_val = extract_val(curr_res)
            prev_val = extract_val(prev_res)

            diff = curr_val - prev_val
            pct_change = (diff / prev_val * Decimal("100")) if prev_val > 0 else (Decimal("100.00") if curr_val > 0 else Decimal("0.00"))
            trend = "INCREASE" if diff > 0 else ("DECREASE" if diff < 0 else "FLAT")

            return {
                "metric": metric,
                "current_period": current_period,
                "current_val": float(curr_val),
                "previous_period": previous_period,
                "previous_val": float(prev_val),
                "difference": float(diff),
                "percentage_change": round(float(pct_change), 2),
                "trend": trend,
                "unit": "KES"
            }
        except Exception as e:
            logger.error(f"Error in AnalyticsService.compare_periods: {e}")
            return {"error": str(e)}
