import logging
from decimal import Decimal
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.database_models import DeviceInstallment, Member
from app.services.ledger_engine import LedgerEngine
from app.services.audit_engine import AuditEngine
from app.core.config import settings

logger = logging.getLogger(__name__)

class DeviceService:
    @classmethod
    async def finance_device(
        cls,
        db: AsyncSession,
        member_id: UUID,
        device_type: str,
        imei: str,
        total_cost: Decimal,
        monthly_installment: Decimal,
        posted_by: Optional[UUID] = None
    ) -> DeviceInstallment:
        """
        Finances a mobile device for a member.
        Creates DeviceInstallment record and writes general ledger rows.
        """
        # Validate IMEI uniqueness
        imei_q = await db.execute(select(DeviceInstallment).filter(DeviceInstallment.imei == imei))
        if imei_q.scalars().first():
            raise ValueError(f"IMEI {imei} is already registered in the system.")

        member_q = await db.execute(select(Member).filter(Member.id == member_id))
        if not member_q.scalars().first():
            raise ValueError("Member not found.")

        installment = DeviceInstallment(
            member_id=member_id,
            device_type=device_type,
            imei=imei,
            total_cost=total_cost,
            monthly_installment=monthly_installment,
            paid_amount=Decimal("0.00"),
            outstanding_balance=total_cost,
            arrears=Decimal("0.00"),
            payment_status="ACTIVE",
            lock_status="UNLOCKED"
        )
        db.add(installment)
        await db.flush() # Populate installment.id

        # Post to general ledger: Debit Device Receivable, Credit Sales
        await LedgerEngine.post_device_issuance(
            db=db,
            member_id=member_id,
            installment_id=installment.id,
            total_cost=total_cost,
            posted_by=posted_by
        )

        await db.flush()

        await AuditEngine.log_action(
            db=db,
            action="DEVICE_FINANCE_INIT",
            user_id=posted_by,
            member_id=member_id,
            new_state={
                "installment_id": installment.id,
                "imei": imei,
                "cost": total_cost,
                "monthly_installment": monthly_installment
            }
        )

        return installment

    @classmethod
    async def process_payment(
        cls,
        db: AsyncSession,
        installment_id: UUID,
        amount: Decimal,
        transaction_reference: str,
        posted_by: Optional[UUID] = None
    ) -> DeviceInstallment:
        """
        Processes a repayment towards a financed device.
        Decreases outstanding balance and triggers locking evaluation.
        """
        q = await db.execute(select(DeviceInstallment).filter(DeviceInstallment.id == installment_id))
        device = q.scalars().first()
        if not device:
            raise ValueError("Device record not found.")

        if device.payment_status == "PAID":
            raise ValueError("Device financing is already fully paid.")

        prev_state = {
            "paid_amount": device.paid_amount,
            "outstanding_balance": device.outstanding_balance,
            "lock_status": device.lock_status
        }

        # Apply payment
        device.paid_amount += amount
        device.outstanding_balance = max(Decimal("0.00"), device.outstanding_balance - amount)
        device.last_payment_date = datetime.utcnow()

        # Update payment status
        if device.outstanding_balance <= 0:
            device.payment_status = "PAID"
            device.arrears = Decimal("0.00")
            # Automatically trigger unlock if locked
            if device.lock_status == "LOCKED":
                await cls._lock_unlock_device_api(device.imei, lock=False)
                device.lock_status = "UNLOCKED"
        else:
            # Re-evaluate arrears based on payment duration
            # Simple assumption: arrears = (Expected paid so far) - actual paid
            months_financed = max(1, (datetime.utcnow() - device.created_at).days // 30)
            expected_paid = min(device.total_cost, device.monthly_installment * months_financed)
            device.arrears = max(Decimal("0.00"), expected_paid - device.paid_amount)
            
            # If arrears are cleared, unlock device
            if device.arrears <= 0 and device.lock_status == "LOCKED":
                await cls._lock_unlock_device_api(device.imei, lock=False)
                device.lock_status = "UNLOCKED"

        # Post payment to General Ledger
        await LedgerEngine.post_device_payment(
            db=db,
            member_id=device.member_id,
            installment_id=device.id,
            amount=amount,
            reference_id=UUID(int=0) if not transaction_reference else transaction_reference, # placeholder if string ref is used
            posted_by=posted_by
        )

        await db.flush()

        await AuditEngine.log_action(
            db=db,
            action="DEVICE_PAYMENT",
            user_id=posted_by,
            member_id=device.member_id,
            previous_state=prev_state,
            new_state={
                "installment_id": device.id,
                "amount": amount,
                "outstanding_balance": device.outstanding_balance,
                "lock_status": device.lock_status
            }
        )

        return device

    @classmethod
    async def evaluate_device_locks(cls, db: AsyncSession) -> None:
        """
        Batch job run by Celery to lock devices in arrears beyond threshold days.
        """
        threshold_date = datetime.utcnow() - timedelta(days=settings.LIPA_MDOGO_MDOGO_OVERDUE_DAYS_LOCK)
        
        # Select active devices where last payment date is past threshold, or they haven't paid and creation date is past threshold
        q = await db.execute(
            select(DeviceInstallment)
            .filter(
                DeviceInstallment.payment_status == "ACTIVE",
                DeviceInstallment.lock_status == "UNLOCKED",
                (
                    (DeviceInstallment.last_payment_date < threshold_date) |
                    ((DeviceInstallment.last_payment_date == None) & (DeviceInstallment.created_at < threshold_date))
                )
            )
        )
        devices_to_lock = q.scalars().all()

        for device in devices_to_lock:
            # Double check if in actual arrears
            months_financed = max(1, (datetime.utcnow() - device.created_at).days // 30)
            expected_paid = min(device.total_cost, device.monthly_installment * months_financed)
            device.arrears = max(Decimal("0.00"), expected_paid - device.paid_amount)
            
            if device.arrears > 0:
                success = await cls._lock_unlock_device_api(device.imei, lock=True)
                if success:
                    device.lock_status = "LOCKED"
                    device.payment_status = "OVERDUE"
                    
                    await AuditEngine.log_action(
                        db=db,
                        action="DEVICE_LOCK_AUTOMATIC",
                        member_id=device.member_id,
                        previous_state={"lock_status": "UNLOCKED"},
                        new_state={"lock_status": "LOCKED", "arrears": device.arrears}
                    )
        await db.commit()

    @staticmethod
    async def _lock_unlock_device_api(imei: str, lock: bool) -> bool:
        """
        External locking utility wrapper.
        Connects to device lock vendor (e.g. Google Device Lock Controller).
        """
        action = "LOCK" if lock else "UNLOCK"
        logger.info(f"Sending remote API request to {action} device IMEI: {imei}")
        # In production, this would execute HTTP POST requests to the device control portal.
        # e.g., httpx.post("https://devicelockapi.com/v1/commands", json={"imei": imei, "cmd": action})
        return True
