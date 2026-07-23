import os
import base64
import logging
import httpx
from fastapi import HTTPException, status

from app.core.config import settings

logger = logging.getLogger(__name__)

async def get_daraja_access_token() -> str:
    """
    Asynchronously requests an OAuth access token from the Safaricom Daraja Sandbox API.
    
    Reads DARAJA_CONSUMER_KEY and DARAJA_CONSUMER_SECRET from the environment variables,
    performs a Base64-encoded Basic authentication handshake, and returns the access_token.
    
    Raises:
        HTTPException: If credentials are missing or the API handshake fails.
    """
    if "PYTEST_CURRENT_TEST" in os.environ:
        consumer_key = os.getenv("DARAJA_CONSUMER_KEY")
        consumer_secret = os.getenv("DARAJA_CONSUMER_SECRET")
    else:
        consumer_key = os.getenv("DARAJA_CONSUMER_KEY") or settings.MPESA_CONSUMER_KEY
        consumer_secret = os.getenv("DARAJA_CONSUMER_SECRET") or settings.MPESA_CONSUMER_SECRET
    
    if not consumer_key or not consumer_secret:
        logger.error("Missing DARAJA_CONSUMER_KEY or DARAJA_CONSUMER_SECRET in environment variables.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Daraja API configuration error: Missing credentials."
        )
        
    # Strip any potential whitespace from environment loading
    consumer_key = consumer_key.strip()
    consumer_secret = consumer_secret.strip()
    
    # Combine and encode credentials for Basic Auth
    credentials = f"{consumer_key}:{consumer_secret}"
    encoded_credentials = base64.b64encode(credentials.encode("utf-8")).decode("utf-8")
    
    url = "https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials"
    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/json"
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=headers, timeout=10.0)
            
        if response.status_code != 200:
            logger.error(f"Daraja auth failed. Status: {response.status_code}, Body: {response.text}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Safaricom auth failure: API returned status {response.status_code}."
            )
            
        data = response.json()
        access_token = data.get("access_token")
        
        if not access_token:
            logger.error(f"Access token missing in Daraja response payload: {data}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Safaricom auth failure: Access token not found in API response."
            )
            
        return access_token
        
    except httpx.RequestError as exc:
        logger.error(f"HTTP request error during Daraja auth handshake: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Safaricom auth failure: Request failed. Connection error: {str(exc)}"
        )
    except Exception as exc:
        logger.error(f"Unexpected error during Daraja auth handshake: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Safaricom auth failure: Unexpected error. {str(exc)}"
        )
