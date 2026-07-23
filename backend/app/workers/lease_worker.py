import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import async_session_factory
from app.models.database_models import DeviceLease
from app.services.audit_engine import AuditEngine

logger = logging.getLogger(__name__)

async def trigger_mock_knox_hook(imei: str, lock: bool) -> bool:
    """
    Sends request to mock Samsung Knox HTTP locking API.
    """
    action = "LOCK" if lock else "UNLOCK"
    url = f"https://api.mockknox.sacco.com/v1/devices/{imei}/{action.lower()}"
    logger.info(f"Triggering mock Knox hook for IMEI {imei} to {action} at {url}")
    
    # Simulate API interaction
    await asyncio.sleep(0.05)
    logger.info(f"Knox device {action} command simulated successfully for IMEI: {imei}")
    return True

async def check_lease_arrears_and_lock() -> None:
    """
    Scans all device leases. If a member misses 2+ weeks of installments,
    locks the device and triggers Knox lock.
    """
    async with async_session_factory() as db:
        logger.info("Starting weekly background lease arrears audit...")
        query = select(DeviceLease).filter(DeviceLease.lock_state != "LOCKED")
        res = await db.execute(query)
        leases = res.scalars().all()
        
        now = datetime.utcnow()
        for lease in leases:
            days_since = (now - lease.created_at).days
            weeks_since = max(1, days_since // 7)
            
            # Expected paid amount
            expected_paid = min(lease.total_device_cost, lease.weekly_installment_amount * weeks_since)
            arrears = max(Decimal("0.00"), expected_paid - lease.amount_paid)
            
            # Lock if arrears is 2+ weeks of installments
            if arrears >= lease.weekly_installment_amount * 2:
                logger.warning(f"Device lease {lease.id} is in arrears by {arrears} (2+ weeks). Locking device IMEI: {lease.device_imei}")
                
                prev_state = lease.lock_state
                lease.lock_state = "LOCKED"
                lease.updated_at = now
                
                # Trigger lock
                await trigger_mock_knox_hook(lease.device_imei, lock=True)
                
                await AuditEngine.log_action(
                    db=db,
                    action="DEVICE_LEASE_AUTO_LOCK",
                    member_id=lease.member_id,
                    previous_state={"lock_state": prev_state},
                    new_state={"lock_state": "LOCKED", "arrears": str(arrears)}
                )
                
        await db.commit()
        logger.info("Background lease arrears audit completed.")
