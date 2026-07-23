import pytest
from fastapi import status
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient
from uuid import uuid4

from app.main import app

@pytest.mark.asyncio
async def test_stk_push_endpoint_success():
    # We patch the initiate_stk_push function in MpesaService
    with patch("app.services.mpesa_service.MpesaService.initiate_stk_push", new_callable=AsyncMock) as mock_stk:
        mock_stk.return_value = {
            "ResponseCode": "0",
            "ResponseDescription": "Success. Request accepted for processing",
            "CheckoutRequestID": "ws_CO_123456",
            "MerchantRequestID": "mock_merchant_id"
        }
        
        import httpx
        async with AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
            payload = {
                "member_id": str(uuid4()),
                "phone_number": "254712345678",
                "amount": 100
            }
            
            response = await ac.post("/api/v1/mpesa/stkpush", json=payload)
            
            assert response.status_code == status.HTTP_202_ACCEPTED
            assert response.json()["CheckoutRequestID"] == "ws_CO_123456"
            mock_stk.assert_called_once()
