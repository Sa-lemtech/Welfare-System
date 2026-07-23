import asyncio
from uuid import uuid4
from sqlalchemy import select
from app.core.database import async_session_factory
from app.core.security import get_password_hash
from app.models.database_models import Permission, Role, User
from app.core.permissions import Roles, Permissions

async def seed_data():
    async with async_session_factory() as db:
        print("Starting database seeding...")
        
        # 1. Seed Permissions
        permission_list = [
            {"code": Permissions.MEMBER_CREATE, "description": "Create new member profiles"},
            {"code": Permissions.MEMBER_VIEW, "description": "View member details and balances"},
            {"code": Permissions.MEMBER_UPDATE, "description": "Update member demographics"},
            {"code": Permissions.MEMBER_DELETE, "description": "Deactivate/Remove member records"},
            {"code": Permissions.MEMBER_KYC_VERIFY, "description": "Approve/Reject member KYC documents"},
            {"code": Permissions.LOAN_APPLY, "description": "Submit loan applications"},
            {"code": Permissions.LOAN_VIEW, "description": "View loan status and outstanding details"},
            {"code": Permissions.LOAN_APPROVE, "description": "Approve/Reject loan applications"},
            {"code": Permissions.LOAN_DISBURSE, "description": "Disburse approved loan amounts"},
            {"code": Permissions.LOAN_REPAY, "description": "Post/Process loan repayments"},
            {"code": Permissions.LOAN_RESTRUCTURE, "description": "Restructure loan terms (reschedule/refinance)"},
            {"code": Permissions.LEDGER_POST, "description": "Post direct journal entries to Ledger"},
            {"code": Permissions.LEDGER_VIEW, "description": "View general ledger accounts and transactions"},
            {"code": Permissions.LEDGER_RECONCILE, "description": "Run general ledger reconciliation tasks"},
            {"code": Permissions.PAYMENT_REVERSE, "description": "Reverse posted transactions/payments"},
            {"code": Permissions.DEVICE_MANAGE, "description": "Manage device financing listings and IMEI listings"},
            {"code": Permissions.DEVICE_LOCK_OVERRIDE, "description": "Manually lock/unlock member devices"},
            {"code": Permissions.SYSTEM_SETTINGS_UPDATE, "description": "Modify system global rules and configurations"},
            {"code": Permissions.AUDIT_LOG_VIEW, "description": "View system admin audit logs"},
        ]
        
        db_permissions = {}
        for p_data in permission_list:
            q = await db.execute(select(Permission).filter(Permission.code == p_data["code"]))
            p = q.scalars().first()
            if not p:
                p = Permission(id=uuid4(), code=p_data["code"], description=p_data["description"])
                db.add(p)
                print(f"Created permission: {p_data['code']}")
            db_permissions[p_data["code"]] = p
            
        await db.flush()
        
        # 2. Seed Roles
        role_list = [
            {"name": Roles.SUPER_ADMIN, "description": "Full access to all system features and administration"},
            {"name": Roles.TREASURER, "description": "Accounting and ledger posting, financial reporting"},
            {"name": Roles.CHAIRPERSON, "description": "High level administration and loan approvals"},
            {"name": Roles.LOANS_OFFICER, "description": "Applies for, processes, and disburses loans"},
            {"name": Roles.AUDITOR, "description": "Read-only access to accounts and system audit logs"},
            {"name": Roles.SUPPORT, "description": "Member management and device locking management"},
            {"name": Roles.READ_ONLY, "description": "Basic view-only access across the board"},
        ]
        
        db_roles = {}
        for r_data in role_list:
            q = await db.execute(select(Role).filter(Role.name == r_data["name"]))
            r = q.scalars().first()
            if not r:
                r = Role(id=uuid4(), name=r_data["name"], description=r_data["description"])
                db.add(r)
                print(f"Created role: {r_data['name']}")
            db_roles[r_data["name"]] = r
            
        await db.flush()
        
        # 3. Assign Permissions to Roles (Super Admin gets all)
        super_admin_role = db_roles[Roles.SUPER_ADMIN]
        # Refresh relationships to avoid duplicate mappings
        await db.refresh(super_admin_role, ["permissions"])
        existing_permissions = {p.code for p in super_admin_role.permissions}
        for code, perm in db_permissions.items():
            if code not in existing_permissions:
                super_admin_role.permissions.append(perm)
                print(f"Assigned permission {code} to role {Roles.SUPER_ADMIN}")
                
        await db.flush()
        
        # 4. Seed default Super Admin user
        admin_username = "admin"
        q_user = await db.execute(select(User).filter(User.username == admin_username))
        admin_user = q_user.scalars().first()
        if not admin_user:
            admin_user = User(
                id=uuid4(),
                username=admin_username,
                email="admin@welfare.sacco",
                hashed_password=get_password_hash("AdminPassword123!"),
                full_name="System Administrator",
                role_id=super_admin_role.id,
                is_active=True
            )
            db.add(admin_user)
            print(f"Created default user '{admin_username}' with password 'AdminPassword123!'")
            
        await db.commit()
        print("Database seeding completed successfully.")

if __name__ == "__main__":
    asyncio.run(seed_data())
