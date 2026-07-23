from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.core.database import get_db
from app.schemas.schemas import MpesaStkPushRequest, MpesaTransactionResponse
from app.services.mpesa_service import MpesaService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mpesa", tags=["M-Pesa API Integration"])

@router.post("/stkpush", status_code=status.HTTP_202_ACCEPTED)
async def initiate_stk_push(
    request_in: MpesaStkPushRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Triggers an STK push transaction prompt directly to the member's handset.
    """
    try:
        response = await MpesaService.initiate_stk_push(
            db=db,
            member_id=request_in.member_id,
            amount=request_in.amount,
            phone_number=request_in.phone_number,
            reference_type="SAVINGS"
        )
        return response
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"STK Push failed: {str(e)}"
        )

@router.post("/callback", status_code=status.HTTP_200_OK)
async def mpesa_callback(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    # print("DEBUG: Callback received! Payload:", await request.json(), flush=True)
    logger.info(f"DEBUG: Callback received! Payload: {await request.json()}")
    try:
        payload = await request.json()
        await MpesaService.process_callback(db, payload)
        # print("DEBUG: Database operation completed successfully.", flush=True)
        logger.info("DEBUG: Database operation completed successfully.")
        return {"ResultCode": 0, "ResultDesc": "Success"}
    except Exception as e:
        # print(f"CRITICAL ERROR: The database save failed because: {str(e)}", flush=True)
        logger.error(f"CRITICAL ERROR: The database save failed because: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"ResultCode": 1, "ResultDesc": "Internal Callback Handling Error"}
