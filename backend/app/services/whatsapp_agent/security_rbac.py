import uuid
import logging
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Any, Optional, Set
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database_models import AuditLog

logger = logging.getLogger(__name__)

class RoleEnum(str, Enum):
    MEMBER = "MEMBER"
    TREASURER = "TREASURER"
    ADMINISTRATOR = "ADMINISTRATOR"

class ToolCategory(str, Enum):
    MEMBER_SERVICE = "MemberService"
    LOAN_SERVICE = "LoanService"
    CONTRIBUTION_SERVICE = "ContributionService"
    FINANCE_SERVICE = "FinanceService"
    REPORTING_SERVICE = "ReportingService"
    NOTIFICATION_SERVICE = "NotificationService"
    DASHBOARD_SERVICE = "DashboardService"
    ANALYTICS_SERVICE = "AnalyticsService"
    COMPARISON_SERVICE = "ComparisonService"
    RISK_SERVICE = "RiskIntelligenceService"

# RBAC Matrix mapping roles to permitted tool categories
ROLE_PERMISSIONS: Dict[RoleEnum, Set[ToolCategory]] = {
    RoleEnum.MEMBER: {
        ToolCategory.MEMBER_SERVICE,
        ToolCategory.LOAN_SERVICE,
        ToolCategory.CONTRIBUTION_SERVICE,
        ToolCategory.NOTIFICATION_SERVICE
    },
    RoleEnum.TREASURER: {
        ToolCategory.MEMBER_SERVICE,
        ToolCategory.LOAN_SERVICE,
        ToolCategory.CONTRIBUTION_SERVICE,
        ToolCategory.FINANCE_SERVICE,
        ToolCategory.REPORTING_SERVICE,
        ToolCategory.NOTIFICATION_SERVICE,
        ToolCategory.DASHBOARD_SERVICE,
        ToolCategory.ANALYTICS_SERVICE,
        ToolCategory.COMPARISON_SERVICE
    },
    RoleEnum.ADMINISTRATOR: {
        ToolCategory.MEMBER_SERVICE,
        ToolCategory.LOAN_SERVICE,
        ToolCategory.CONTRIBUTION_SERVICE,
        ToolCategory.FINANCE_SERVICE,
        ToolCategory.REPORTING_SERVICE,
        ToolCategory.NOTIFICATION_SERVICE,
        ToolCategory.DASHBOARD_SERVICE,
        ToolCategory.ANALYTICS_SERVICE,
        ToolCategory.COMPARISON_SERVICE,
        ToolCategory.RISK_SERVICE
    }
}

# Restricted functions that even permitted categories block for non-admin/treasurer
RESTRICTED_MEMBER_FUNCTIONS: Set[str] = {
    "searchMembers",
    "getPendingLoans",
    "getApprovedLoans",
    "getRejectedLoans",
    "getOverdueLoans",
    "getLoanDefaulters",
    "getMembersInArrears",
    "getHighRiskLoans",
    "detectDuplicateMembers",
    "detectSuspiciousTransactions"
}

@dataclass
class SecurityContext:
    user_id: Optional[uuid.UUID]
    member_id: Optional[uuid.UUID]
    phone_number: str
    role: RoleEnum = RoleEnum.MEMBER
    sacco_id: Optional[str] = "DEFAULT_SACCO"

class SecurityRBACInterceptor:
    """
    Security interceptor enforcing RBAC rules and auto-scoping self inquiries.
    """

    @classmethod
    def is_authorized(
        cls,
        context: SecurityContext,
        tool_name: str,
        category: ToolCategory
    ) -> bool:
        """
        Check if role has permission to execute specified tool category and function.
        """
        allowed_categories = ROLE_PERMISSIONS.get(context.role, set())
        if category not in allowed_categories:
            logger.warning(
                f"RBAC Violation: Role '{context.role}' attempted tool category '{category}' (tool: {tool_name})"
            )
            return False

        if context.role == RoleEnum.MEMBER and tool_name in RESTRICTED_MEMBER_FUNCTIONS:
            logger.warning(
                f"RBAC Violation: Member '{context.member_id}' attempted restricted function '{tool_name}'"
            )
            return False

        return True

    @classmethod
    def sanitize_and_scope_params(
        cls,
        context: SecurityContext,
        tool_name: str,
        kwargs: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enforce strict self-service parameters for MEMBER role.
        Overwrites any target user/member ID parameter to force caller's own ID.
        """
        scoped = dict(kwargs)
        if context.role == RoleEnum.MEMBER:
            # Overwrite member_id or user_id parameters to caller's verified member_id
            if "member_id" in scoped:
                scoped["member_id"] = str(context.member_id) if context.member_id else scoped["member_id"]
            if "user_id" in scoped:
                scoped["user_id"] = str(context.member_id) if context.member_id else scoped["user_id"]
        return scoped

    @classmethod
    async def log_audit_trail(
        cls,
        db: AsyncSession,
        context: SecurityContext,
        intent: str,
        tool_name: str,
        params: Dict[str, Any],
        status: str = "SUCCESS",
        execution_time_ms: int = 0
    ) -> None:
        """
        Writes immutable structured audit entry into DB.
        """
        try:
            audit_record = AuditLog(
                user_id=context.user_id,
                member_id=context.member_id,
                timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
                action=f"AI_TOOL_CALL:{intent}:{tool_name}",
                previous_value=None,
                new_value=json.dumps({
                    "role": context.role.value,
                    "phone": context.phone_number,
                    "tool": tool_name,
                    "params": {k: str(v) for k, v in params.items()},
                    "status": status,
                    "execution_time_ms": execution_time_ms
                }),
                source_ip="AI_AGENT_GATEWAY",
                device_info="WHATSAPP_COPILOT"
            )
            db.add(audit_record)
            await db.flush()
        except Exception as e:
            logger.error(f"Failed writing audit trail log: {e}")
            await db.rollback()
