import pytest
import os
import httpx
from fastapi import HTTPException
from unittest.mock import AsyncMock, patch
from app.services.safaricom_stk import initiate_stk_push

@pytest.mark.asyncio
async def test_initiate_stk_push_success():
    env_mock = {
        "DARAJA_BUSINESS_SHORTCODE": "174379",
        "DARAJA_PASSKEY": "mock_passkey_123",
        "DARAJA_CALLBACK_URL": "https://callback.url/webhook"
    }
    
    with patch.dict(os.environ, env_mock):
        mock_response = httpx.Response(
            status_code=200,
            json={
                "MerchantRequestID": "29115-34626-1",
                "CheckoutRequestID": "ws_CO_02072026135500",
                "ResponseCode": "0",
                "ResponseDescription": "Success. Request accepted for processing",
                "CustomerMessage": "Success. Request accepted for processing"
            }
        )
        
        with patch("app.services.safaricom_stk.get_daraja_access_token", new_callable=AsyncMock) as mock_token, \
             patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            
            mock_token.return_value = "mock_access_token"
            mock_post.return_value = mock_response
            
            res = await initiate_stk_push("0712345678", 500)
            
            assert res["CheckoutRequestID"] == "ws_CO_02072026135500"
            assert res["ResponseCode"] == "0"
            mock_token.assert_called_once()
            mock_post.assert_called_once()

@pytest.mark.asyncio
async def test_initiate_stk_push_missing_config():
    with patch.dict(os.environ, {
        "DARAJA_BUSINESS_SHORTCODE": "",
        "DARAJA_PASSKEY": "",
        "DARAJA_CALLBACK_URL": ""
    }):
        with pytest.raises(HTTPException) as exc_info:
            await initiate_stk_push("0712345678", 500)
        assert exc_info.value.status_code == 500
        assert "Missing shortcode" in exc_info.value.detail

@pytest.mark.asyncio
async def test_initiate_stk_push_invalid_phone():
    env_mock = {
        "DARAJA_BUSINESS_SHORTCODE": "174379",
        "DARAJA_PASSKEY": "mock_passkey",
        "DARAJA_CALLBACK_URL": "https://callback.url"
    }
    with patch.dict(os.environ, env_mock):
        # Phone number too short
        with pytest.raises(HTTPException) as exc_info:
            await initiate_stk_push("12345", 500)
        assert exc_info.value.status_code == 400
        assert "Invalid phone number" in exc_info.value.detail

@pytest.mark.asyncio
async def test_initiate_stk_push_failed_api():
    env_mock = {
        "DARAJA_BUSINESS_SHORTCODE": "174379",
        "DARAJA_PASSKEY": "mock_passkey",
        "DARAJA_CALLBACK_URL": "https://callback.url"
    }
    with patch.dict(os.environ, env_mock):
        mock_response = httpx.Response(
            status_code=500,
            text="Internal Server Error"
        )
        
        with patch("app.services.safaricom_stk.get_daraja_access_token", new_callable=AsyncMock) as mock_token, \
             patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            
            mock_token.return_value = "mock_token"
            mock_post.return_value = mock_response
            
            with pytest.raises(HTTPException) as exc_info:
                await initiate_stk_push("0712345678", 500)
            assert exc_info.value.status_code == 500
            assert "API returned status 500" in exc_info.value.detail
