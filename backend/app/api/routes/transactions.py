from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from decimal import Decimal
import logging

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.database_models import MpesaCallback, Member, MpesaTransaction, User
from app.schemas.schemas import MpesaCallbackResponse
from app.services.ledger_engine import LedgerEngine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/transactions", tags=["M-Pesa Callbacks Monitor API"])

@router.post("/callback", status_code=status.HTTP_200_OK)
async def mpesa_callback(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Validation and Confirmation hook for M-Pesa payments.
    On success, automatically registers a general ledger contribution.
    """
    try:
        payload = await request.json()
        logger.info(f"Incoming Safaricom Callback Payload: {payload}")
        
        body = payload.get("Body", {})
        stk = body.get("stkCallback", {})
        if not stk:
            return {"ResultCode": 1, "ResultDesc": "Invalid payload structure."}
            
        checkout_id = stk.get("CheckoutRequestID")
        merchant_id = stk.get("MerchantRequestID")
        result_code = stk.get("ResultCode")
        result_desc = stk.get("ResultDesc")
        
        # Extract callback metadata (Amount, MpesaReceiptNumber, PhoneNumber)
        amount = Decimal("0.00")
        phone = ""
        metadata = stk.get("CallbackMetadata", {})
        for item in metadata.get("Item", []):
            name = item.get("Name")
            value = item.get("Value")
            if name == "Amount":
                amount = Decimal(str(value))
            elif name == "PhoneNumber":
                phone = str(value)
                
        # Resolve member_id
        # First, search MpesaTransaction matching checkout_request_id
        q_txn = await db.execute(select(MpesaTransaction).filter(MpesaTransaction.checkout_request_id == checkout_id))
        txn = q_txn.scalars().first()
        member_id = None
        
        if txn:
            member_id = txn.member_id
        elif phone:
            # Fallback to search Member by phone suffix
            phone_suffix = phone[-9:]
            q_mem = await db.execute(select(Member).filter(Member.phone_number.like(f"%{phone_suffix}")))
            mem = q_mem.scalars().first()
            if mem:
                member_id = mem.id
                
        # Determine status
        status = "SUCCESS" if result_code == 0 else "FAILED"
        if result_code == 1032:
            result_desc = "User input wrong PIN or cancelled transaction"
            
        callback_record = MpesaCallback(
            checkout_request_id=checkout_id,
            merchant_request_id=merchant_id,
            member_id=member_id,
            amount=amount,
            status=status,
            safaricom_error_code=str(result_code),
            error_description=result_desc
        )
        db.add(callback_record)
        await db.flush()
        
        # If success, dynamically post to General Ledger
        if status == "SUCCESS" and member_id:
            await LedgerEngine.post_contribution(
                db=db,
                member_id=member_id,
                amount=amount,
                reference_id=callback_record.id,
                reference_type="MPESA_DEPOSIT"
            )
            logger.info(f"Processed Successful Callback for Member {member_id}: Posted double-entry ledger.")
            
        return {"ResultCode": 0, "ResultDesc": "Callback processed successfully."}
        
    except Exception as e:
        logger.error(f"Error handling Safaricom callback: {e}")
        return {"ResultCode": 1, "ResultDesc": "Internal callback processing error."}

@router.get("/callbacks", response_model=List[MpesaCallbackResponse])
async def get_callbacks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Returns latest M-Pesa transaction callbacks for the live monitor view.
    """
    q = select(MpesaCallback).order_by(MpesaCallback.created_at.desc()).limit(50)
    res = await db.execute(q)
    return res.scalars().all()
