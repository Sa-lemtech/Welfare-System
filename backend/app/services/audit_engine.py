import json
from typing import Any, Optional, Dict
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Request

from app.models.database_models import AuditLog

class AuditEngine:
    @classmethod
    async def log_action(
        cls,
        db: AsyncSession,
        action: str,
        user_id: Optional[UUID] = None,
        member_id: Optional[UUID] = None,
        previous_state: Optional[Any] = None,
        new_state: Optional[Any] = None,
        request: Optional[Request] = None
    ) -> AuditLog:
        """
        Inserts an immutable audit log entry.
        Serializes previous and new states to JSON string representation if they are dictionaries or objects.
        Extracts IP and Device Info from FastAPI Request if available.
        """
        # Serialize states
        prev_str = cls._serialize(previous_state)
        new_str = cls._serialize(new_state)

        # Extract request metadata
        source_ip = None
        device_info = None
        if request:
            source_ip = request.client.host if request.client else None
            device_info = request.headers.get("user-agent")

        log_entry = AuditLog(
            user_id=user_id,
            member_id=member_id,
            action=action,
            previous_value=prev_str,
            new_value=new_str,
            source_ip=source_ip,
            device_info=device_info
        )
        
        db.add(log_entry)
        await db.flush() # flush to populate ID immediately in transaction
        return log_entry

    @staticmethod
    def _serialize(val: Any) -> Optional[str]:
        if val is None:
            return None
        if isinstance(val, str):
            return val
        if isinstance(val, (int, float, bool)):
            return str(val)
        try:
            # Try parsing dicts/lists or Pydantic models
            if hasattr(val, "model_dump"):
                return json.dumps(val.model_dump(), default=str)
            return json.dumps(val, default=str)
        except Exception:
            return str(val)
