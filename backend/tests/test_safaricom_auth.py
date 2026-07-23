import pytest
import os
import httpx
from fastapi import HTTPException
from unittest.mock import AsyncMock, patch
from app.services.safaricom_auth import get_daraja_access_token

@pytest.mark.asyncio
async def test_get_daraja_access_token_success():
    with patch.dict(os.environ, {
        "DARAJA_CONSUMER_KEY": "mock_key",
        "DARAJA_CONSUMER_SECRET": "mock_secret"
    }):
        mock_response = httpx.Response(
            status_code=200,
            json={"access_token": "mock_access_token_123"}
        )
        
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            token = await get_daraja_access_token()
            assert token == "mock_access_token_123"
            mock_get.assert_called_once()

@pytest.mark.asyncio
async def test_get_daraja_access_token_missing_credentials():
    # Setup mock env vars without the keys
    with patch.dict(os.environ, {
        "DARAJA_CONSUMER_KEY": "",
        "DARAJA_CONSUMER_SECRET": ""
    }):
        with pytest.raises(HTTPException) as exc_info:
            await get_daraja_access_token()
        assert exc_info.value.status_code == 500
        assert "Missing credentials" in exc_info.value.detail

@pytest.mark.asyncio
async def test_get_daraja_access_token_failed_api_call():
    with patch.dict(os.environ, {
        "DARAJA_CONSUMER_KEY": "mock_key",
        "DARAJA_CONSUMER_SECRET": "mock_secret"
    }):
        mock_response = httpx.Response(
            status_code=400,
            text="Invalid client credentials"
        )
        
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            with pytest.raises(HTTPException) as exc_info:
                await get_daraja_access_token()
            assert exc_info.value.status_code == 500
            assert "API returned status 400" in exc_info.value.detail
