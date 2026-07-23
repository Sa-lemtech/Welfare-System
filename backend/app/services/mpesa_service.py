import base64
import logging
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, Optional, Tuple
from uuid import UUID
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.database_models import MpesaTransaction, Member, MpesaCallback
from app.services.ledger_engine import LedgerEngine
from app.services.loan_engine import LoanEngine
from app.services.device_service import DeviceService
from app.services.audit_engine import AuditEngine

logger = logging.getLogger(__name__)

class MpesaService:
    @staticmethod
    async def get_access_token() -> str:
        """
        Fetches M-Pesa Daraja OAuth access token.
        """
        if not settings.MPESA_CONSUMER_KEY or not settings.MPESA_CONSUMER_SECRET:
            logger.warning("M-Pesa credentials not fully set. Returning empty mockup token.")
            return "mock_access_token_123456"

        auth_str = f"{settings.MPESA_CONSUMER_KEY}:{settings.MPESA_CONSUMER_SECRET}"
        encoded_auth = base64.b64encode(auth_str.encode()).decode()
        
        url = "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials"
        if settings.MPESA_ENVIRONMENT == "production":
            url = "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials"

        headers = {"Authorization": f"Basic {encoded_auth}"}
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, headers=headers)
                if response.status_code == 200:
                    return response.json().get("access_token")
                else:
                    logger.error(f"Failed to fetch M-Pesa token: {response.text}")
                    raise ValueError("M-Pesa authentication failed.")
            except Exception as e:
                logger.error(f"Error connecting to Safaricom API: {e}")
                raise

    @classmethod
    def _generate_stk_password_timestamp(cls) -> Tuple[str, str]:
        """
        Generates STK push password and timestamp.
        Password = Base64(Shortcode + Passkey + Timestamp)
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        data_to_hash = f"{settings.MPESA_SHORTCODE}{settings.MPESA_PASSKEY}{timestamp}"
        password = base64.b64encode(data_to_hash.encode()).decode()
        return password, timestamp

    @classmethod
    async def initiate_stk_push(
        cls,
        db: AsyncSession,
        member_id: UUID,
        amount: Decimal,
        phone_number: str,
        reference_id: Optional[UUID] = None,
        reference_type: str = "SAVINGS"
    ) -> Dict[str, Any]:
        """
        Triggers M-Pesa STK Push (Lipa Na M-Pesa Online) to member's phone.
        Saves transaction as PENDING.
        """
        # Ensure phone format is 254XXXXXXXXX
        formatted_phone = phone_number.replace("+", "").strip()
        if formatted_phone.startswith("0"):
            formatted_phone = "254" + formatted_phone[1:]
        elif formatted_phone.startswith("7") or formatted_phone.startswith("1"):
            formatted_phone = "254" + formatted_phone

        # Retrieve Access Token using our credentials
        from app.services.safaricom_auth import get_daraja_access_token
        access_token = await get_daraja_access_token()
        
        # Load configuration directly from environment variables (falling back to settings)
        import os
        if "PYTEST_CURRENT_TEST" in os.environ:
            shortcode = os.getenv("DARAJA_BUSINESS_SHORTCODE", "").strip().replace('"', '').replace("'", "")
            passkey = os.getenv("DARAJA_PASSKEY", "").strip().replace('"', '').replace("'", "")
            callback_url = os.getenv("DARAJA_CALLBACK_URL", "").strip().replace('"', '').replace("'", "")
        else:
            shortcode = (os.getenv("DARAJA_BUSINESS_SHORTCODE") or settings.MPESA_SHORTCODE).strip().replace('"', '').replace("'", "")
            passkey = (os.getenv("DARAJA_PASSKEY") or settings.MPESA_PASSKEY).strip().replace('"', '').replace("'", "")
            callback_url = (os.getenv("DARAJA_CALLBACK_URL") or settings.MPESA_CALLBACK_URL).strip().replace('"', '').replace("'", "")
        
        # Generate timestamp and password
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        password_str = f"{shortcode}{passkey}{timestamp}"
        password = base64.b64encode(password_str.encode("utf-8")).decode("utf-8")
        
        # Payload
        account_ref = f"SACCO{str(member_id)[:8].upper()}"
        payload = {
            "BusinessShortCode": int(shortcode),
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": int(amount),
            "PartyA": int(formatted_phone),
            "PartyB": int(shortcode),
            "PhoneNumber": int(formatted_phone),
            "CallBackURL": callback_url,
            "AccountReference": account_ref,
            "TransactionDesc": f"Payment for {reference_type}"
        }
        
        url = "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
        if settings.MPESA_ENVIRONMENT == "production":
            url = "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
            
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=15.0)
            if response.status_code != 200:
                logger.error(f"Safaricom STK push failed with status {response.status_code}. Response: {response.text}")
                from fastapi import HTTPException, status as fastapi_status
                raise HTTPException(
                    status_code=fastapi_status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Safaricom STK Push failure: API returned status {response.status_code}."
                )
            resp_json = response.json()
            
        checkout_id = resp_json.get("CheckoutRequestID")
        merchant_id = resp_json.get("MerchantRequestID")
        
        txn = MpesaTransaction(
            member_id=member_id,
            reference_id=reference_id,
            reference_type=reference_type,
            merchant_request_id=merchant_id,
            checkout_request_id=checkout_id,
            transaction_type="STK_PUSH",
            amount=amount,
            phone_number=formatted_phone,
            status="PENDING"
        )
        db.add(txn)
        await db.flush()
        return resp_json

    @classmethod
    async def process_callback(cls, db: AsyncSession, callback_payload: Dict[str, Any]) -> None:
        """
        Receives M-Pesa STK Push webhook payload, performs reconciliation,
        and posts funds to Member Savings, Loan repayment, or Device financing ledger.
        """
        logger.info(f"Received M-Pesa Callback Payload: {callback_payload}")
        # print(f"PROCESS CALLBACK RAW PAYLOAD: {callback_payload}", flush=True)
        
        stk_callback = callback_payload.get("Body", {}).get("stkCallback", {})
        if not stk_callback:
            logger.error("Invalid callback format. Missing 'stkCallback' key.")
            # print("ERROR: Invalid callback format. Missing 'stkCallback' key.", flush=True)
            return

        checkout_id = stk_callback.get("CheckoutRequestID")
        merchant_id = stk_callback.get("MerchantRequestID")
        result_code = stk_callback.get("ResultCode")
        result_desc = stk_callback.get("ResultDesc")
        # print(f"PARSED CALLBACK INFO - CheckoutID: {checkout_id}, MerchantID: {merchant_id}, ResultCode: {result_code}, ResultDesc: {result_desc}", flush=True)
        logger.info(f"Parsed callback info - CheckoutID: {checkout_id}, MerchantID: {merchant_id}, ResultCode: {result_code}, ResultDesc: {result_desc}")

        # Extract callback metadata (Amount, PhoneNumber) if available
        amount = Decimal("0.00")
        phone = ""
        metadata = stk_callback.get("CallbackMetadata", {})
        for item in metadata.get("Item", []):
            name = item.get("Name")
            value = item.get("Value")
            if name == "Amount":
                amount = Decimal(str(value))
            elif name == "PhoneNumber":
                phone = str(value)

        # Find matching pending transaction
        q = await db.execute(select(MpesaTransaction).filter(MpesaTransaction.checkout_request_id == checkout_id))
        txn = q.scalars().first()

        # Resolve member_id
        member_id = None
        if txn:
            member_id = txn.member_id
            amount = txn.amount
        elif phone:
            phone_suffix = phone[-9:]
            q_mem = await db.execute(select(Member).filter(Member.phone_number.like(f"%{phone_suffix}")))
            mem = q_mem.scalars().first()
            if mem:
                member_id = mem.id

        # 1. ATOMIC LOGGING: Insert MpesaCallback record before subsequent processing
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
        # print("DEBUG: Raw payload saved to mpesa_callback table.", flush=True)
        logger.info("Raw payload saved to mpesa_callback table.")

        if not txn:
            logger.error(f"Transaction for CheckoutRequestID {checkout_id} not found in database.")
            # print(f"ERROR: Transaction for CheckoutRequestID {checkout_id} not found in database.", flush=True)
            return

        if txn.status != "PENDING":
            logger.warning(f"Transaction {checkout_id} already processed. Current status: {txn.status}")
            # print(f"WARNING: Transaction {checkout_id} already processed. Current status: {txn.status}", flush=True)
            return

        txn.result_code = result_code
        txn.result_desc = result_desc
        txn.raw_callback_payload = str(callback_payload)

        # 0 is the success code in Daraja API
        if result_code == 0:
            txn.status = "COMPLETED"
            
            # Extract receipt number from callback parameters
            receipt_no = None
            callback_items = stk_callback.get("CallbackMetadata", {}).get("Item", [])
            for item in callback_items:
                if item.get("Name") == "MpesaReceiptNumber":
                    receipt_no = item.get("Value")
                    break
            
            txn.mpesa_receipt_number = receipt_no

            # Allocate funds according to reference type
            if txn.reference_type == "SAVINGS" or not txn.reference_type:
                # Post general contribution
                await LedgerEngine.post_contribution(
                    db=db,
                    member_id=txn.member_id,
                    amount=txn.amount,
                    reference_id=txn.id,
                    reference_type="MPESA_DEPOSIT"
                )
            elif txn.reference_type == "LOAN_REPAYMENT":
                # Apply loan repayment
                await LoanEngine.apply_repayment(
                    db=db,
                    loan_id=txn.reference_id,
                    amount=txn.amount,
                    transaction_reference=receipt_no or str(txn.id)
                )
            elif txn.reference_type == "DEVICE_PAYMENT":
                # Process Lipa Mdogo Mdogo installment payment
                await DeviceService.process_payment(
                    db=db,
                    installment_id=txn.reference_id,
                    amount=txn.amount,
                    transaction_reference=receipt_no or str(txn.id)
                )
            
            logger.info(f"Successfully processed M-Pesa payment {checkout_id}. Allocated to: {txn.reference_type}")
            
            await AuditEngine.log_action(
                db=db,
                action="MPESA_PAYMENT_SUCCESS",
                member_id=txn.member_id,
                new_state={"checkout_id": checkout_id, "amount": txn.amount, "receipt": receipt_no}
            )

        else:
            txn.status = "FAILED"
            logger.error(f"CRITICAL: M-Pesa STK push for CheckoutRequestID {checkout_id} failed with non-zero ResultCode: {result_code}. Description: {result_desc}")
            # print(f"FAILED MPESA TXN: CheckoutID={checkout_id}, ResultCode={result_code}, Desc={result_desc}", flush=True)
            
            await AuditEngine.log_action(
                db=db,
                action="MPESA_PAYMENT_FAILED",
                member_id=txn.member_id,
                new_state={"checkout_id": checkout_id, "result_code": result_code, "desc": result_desc}
            )
        
        await db.flush()

    @classmethod
    async def initiate_b2c_payout(
        cls,
        db: AsyncSession,
        member_id: UUID,
        amount: Decimal,
        phone_number: str,
        reference_id: Optional[UUID] = None,
        reference_type: str = "LOAN_DISBURSEMENT"
    ) -> Dict[str, Any]:
        """
        Triggers M-Pesa B2C Payout to member's phone.
        Saves transaction as COMPLETED/SUCCESS immediately if mocked or sandbox,
        or calls Safaricom B2C API.
        """
        formatted_phone = phone_number.replace("+", "").strip()
        if formatted_phone.startswith("0"):
            formatted_phone = "254" + formatted_phone[1:]
        elif formatted_phone.startswith("7") or formatted_phone.startswith("1"):
            formatted_phone = "254" + formatted_phone

        token = await cls.get_access_token()
        
        if token == "mock_access_token_123456" or not settings.MPESA_CONSUMER_KEY:
            mock_receipt = f"B2C_TXN_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
            txn = MpesaTransaction(
                member_id=member_id,
                reference_id=reference_id,
                reference_type=reference_type,
                merchant_request_id="mock_b2c_merchant_id",
                checkout_request_id=f"mock_b2c_checkout_{datetime.utcnow().timestamp()}",
                transaction_type="B2C",
                amount=amount,
                phone_number=formatted_phone,
                mpesa_receipt_number=mock_receipt,
                status="COMPLETED",
                result_code=0,
                result_desc="B2C Payout successful (Mocked)"
            )
            db.add(txn)
            await db.flush()
            return {
                "ResponseCode": "0",
                "ResponseDescription": "Accept the service request successfully (Mocked)",
                "TransactionID": mock_receipt
            }
        
        url = "https://sandbox.safaricom.co.ke/mpesa/b2c/v1/paymentrequest"
        if settings.MPESA_ENVIRONMENT == "production":
            url = "https://sandbox.safaricom.co.ke/mpesa/b2c/v1/paymentrequest"

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        payload = {
            "InitiatorName": settings.MPESA_INITIATOR_NAME,
            "SecurityCredential": settings.MPESA_CREDENTIAL,
            "CommandID": "SalaryPayment",
            "Amount": int(amount),
            "PartyA": settings.MPESA_B2C_SHORTCODE,
            "PartyB": formatted_phone,
            "Remarks": f"Loan Disbursement {str(reference_id)[:8]}",
            "QueueTimeOutURL": settings.MPESA_CALLBACK_URL,
            "ResultURL": settings.MPESA_CALLBACK_URL,
            "Occasion": "LoanDisbursal"
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                resp_json = response.json()
                if response.status_code == 200 and resp_json.get("ResponseCode") == "0":
                    txn = MpesaTransaction(
                        member_id=member_id,
                        reference_id=reference_id,
                        reference_type=reference_type,
                        merchant_request_id=resp_json.get("ConversationID", "b2c_conv"),
                        checkout_request_id=resp_json.get("OriginatorConversationID", "b2c_orig"),
                        transaction_type="B2C",
                        amount=amount,
                        phone_number=formatted_phone,
                        status="PENDING"
                    )
                    db.add(txn)
                    await db.flush()
                    return resp_json
                else:
                    logger.error(f"Safaricom B2C payout failed: {response.text}")
                    raise ValueError(resp_json.get("ResponseDescription", "B2C payout failed."))
            except Exception as e:
                logger.error(f"Failed to connect to Safaricom B2C endpoint: {e}")
                raise
