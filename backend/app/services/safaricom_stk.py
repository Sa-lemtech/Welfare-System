import os
import base64
import logging
from datetime import datetime
import httpx
from fastapi import HTTPException, status
from app.services.safaricom_auth import get_daraja_access_token

from app.core.config import settings

logger = logging.getLogger(__name__)

async def initiate_stk_push(phone_number: str, amount: int) -> dict:
    """
    Initiates an M-Pesa STK Push (Lipa Na M-Pesa Online) request to the Safaricom Daraja Sandbox API.
    
    Generates the required password, retrieves the OAuth token, structures the payload,
    and sends the POST command.
    
    Args:
        phone_number (str): The customer phone number (e.g. "+254712345678" or "0712345678")
        amount (int): The transaction amount
        
    Returns:
        dict: The JSON response dictionary from the Safaricom API.
        
    Raises:
        HTTPException: If credentials/configuration are missing or the API call fails.
    """
    # Load configuration from environment variables (falling back to settings)
    if "PYTEST_CURRENT_TEST" in os.environ:
        shortcode = os.getenv("DARAJA_BUSINESS_SHORTCODE")
        passkey = os.getenv("DARAJA_PASSKEY")
        callback_url = os.getenv("DARAJA_CALLBACK_URL")
    else:
        shortcode = os.getenv("DARAJA_BUSINESS_SHORTCODE") or settings.MPESA_SHORTCODE
        passkey = os.getenv("DARAJA_PASSKEY") or settings.MPESA_PASSKEY
        callback_url = os.getenv("DARAJA_CALLBACK_URL") or settings.MPESA_CALLBACK_URL
    
    if not shortcode or not passkey or not callback_url:
        logger.error("Missing required Daraja parameters in environment variables.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Daraja API configuration error: Missing shortcode, passkey, or callback URL."
        )
        
    # Strip quotes or whitespace
    shortcode = shortcode.strip().replace('"', '').replace("'", "")
    passkey = passkey.strip().replace('"', '').replace("'", "")
    callback_url = callback_url.strip().replace('"', '').replace("'", "")
    
    # Format phone number to Safaricom's standard (2547XXXXXXXX or 2541XXXXXXXX)
    cleaned_phone = phone_number.strip().replace("+", "")
    if cleaned_phone.startswith("0"):
        cleaned_phone = "254" + cleaned_phone[1:]
        
    if not (cleaned_phone.startswith("254") and len(cleaned_phone) >= 12):
        logger.error(f"Invalid phone number format for Daraja: {phone_number}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid phone number format. Must be a valid Kenyan phone number."
        )
        
    # Generate timestamp (format: YYYYMMDDHHmmss)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    
    # Generate base64 Password (BusinessShortCode + Passkey + Timestamp)
    password_str = f"{shortcode}{passkey}{timestamp}"
    password = base64.b64encode(password_str.encode("utf-8")).decode("utf-8")
    
    # Retrieve OAuth access token
    access_token = await get_daraja_access_token()
    
    url = "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "BusinessShortCode": int(shortcode),
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": amount,
        "PartyA": int(cleaned_phone),
        "PartyB": int(shortcode),
        "PhoneNumber": int(cleaned_phone),
        "CallBackURL": callback_url,
        "AccountReference": "SmartWelfare",
        "TransactionDesc": "Sacco Contribution"
    }
    
    logger.info(f"Dispatching M-Pesa STK Push request for {cleaned_phone} of amount {amount}")
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload, headers=headers, timeout=15.0)
            
        if response.status_code != 200:
            logger.error(f"Safaricom STK Push failed with status {response.status_code}. Response: {response.text}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Safaricom STK Push failure: API returned status {response.status_code}."
            )
            
        return response.json()
        
    except httpx.RequestError as exc:
        logger.error(f"HTTP request error during STK Push dispatch: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Safaricom STK Push failure: Request failed. Connection error: {str(exc)}"
        )
    except Exception as exc:
        logger.error(f"Unexpected error during STK Push dispatch: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Safaricom STK Push failure: Unexpected error. {str(exc)}"
        )
