from typing import List
from fastapi import Depends, HTTPException, status
from app.core.security import get_current_user
from app.models.database_models import User

# Standard Role Names
class Roles:
    SUPER_ADMIN = "Super Admin"
    TREASURER = "Treasurer"
    CHAIRPERSON = "Chairperson"
    LOANS_OFFICER = "Loans Officer"
    AUDITOR = "Auditor"
    SUPPORT = "Member Support"
    READ_ONLY = "Read Only"

# Standard Permission Codes
class Permissions:
    # Member permissions
    MEMBER_CREATE = "member:create"
    MEMBER_VIEW = "member:view"
    MEMBER_UPDATE = "member:update"
    MEMBER_DELETE = "member:delete"
    MEMBER_KYC_VERIFY = "member:kyc_verify"

    # Loan permissions
    LOAN_APPLY = "loan:apply"
    LOAN_VIEW = "loan:view"
    LOAN_APPROVE = "loan:approve"
    LOAN_DISBURSE = "loan:disburse"
    LOAN_REPAY = "loan:repay"
    LOAN_RESTRUCTURE = "loan:restructure"

    # Ledger and accounting permissions
    LEDGER_POST = "ledger:post"
    LEDGER_VIEW = "ledger:view"
    LEDGER_RECONCILE = "ledger:reconcile"
    PAYMENT_REVERSE = "payment:reverse"

    # Device financing permissions
    DEVICE_MANAGE = "device:manage"
    DEVICE_LOCK_OVERRIDE = "device:lock_override"

    # System administration permissions
    SYSTEM_SETTINGS_UPDATE = "system:settings_update"
    AUDIT_LOG_VIEW = "audit:log_view"

class PermissionChecker:
    def __init__(self, required_permission: str):
        self.required_permission = required_permission

    async def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        if not current_user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"}
            )
        if not current_user.role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User has no role assigned."
            )
        # Super Admin bypasses all checks
        if current_user.role.name == Roles.SUPER_ADMIN:
            return current_user
            
        # Get permission codes for the current user's role
        try:
            user_permission_codes = [p.code for p in current_user.role.permissions]
        except Exception:
            user_permission_codes = []
        
        if self.required_permission not in user_permission_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Not enough permissions. Required: {self.required_permission}"
            )
            
        return current_user
