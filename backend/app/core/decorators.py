import functools
import inspect
from datetime import datetime
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.database_models import AuditTrail, User

def accountability_log(action_name: str):
    """
    Decorator to automatically log sensitive operations to the audit_trails table.
    Expects the decorated function to have `db: AsyncSession` and `current_user: User` arguments.
    Automatically extracts target record ID (e.g., loan_id, id, etc.) from the arguments.
    """
    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            db = None
            current_user = None
            target_record_id = None
            
            # Inspect keyword arguments
            for key, val in kwargs.items():
                if isinstance(val, AsyncSession):
                    db = val
                elif isinstance(val, User):
                    current_user = val
                elif key in ["loan_id", "id", "member_id", "installment_id"] and isinstance(val, UUID):
                    target_record_id = val
                    
            # Inspect positional arguments if not fully resolved
            sig = inspect.signature(func)
            bound_args = sig.bind_partial(*args, **kwargs)
            bound_args.apply_defaults()
            
            for name, val in bound_args.arguments.items():
                if isinstance(val, AsyncSession):
                    db = val
                elif isinstance(val, User):
                    current_user = val
                elif name in ["loan_id", "id", "member_id", "installment_id"] and isinstance(val, UUID):
                    target_record_id = val

            # Execute decorated function
            result = await func(*args, **kwargs)

            # Write accountability log
            if db and current_user:
                try:
                    details = f"Executed {action_name} successfully."
                    
                    # Extract params from Pydantic schemas in kwargs
                    for k, v in kwargs.items():
                        if hasattr(v, "model_dump"):
                            details += f" Details: {v.model_dump()}"
                            
                    trail = AuditTrail(
                        admin_user_id=current_user.id,
                        action_executed=action_name,
                        target_record_id=target_record_id,
                        timestamp=datetime.utcnow(),
                        details=details[:255]
                    )
                    db.add(trail)
                    await db.flush()
                except Exception as e:
                    print(f"Failed to log audit trail: {e}")

            return result
        return wrapper
    return decorator
