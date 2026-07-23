import os
import sys
import asyncio
from unittest.mock import patch
from dotenv import load_dotenv

# Ensure we load env variables with override
load_dotenv(override=True)

# Add project root to path to ensure app imports resolve correctly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.services.whatsapp_agent.router import handle_whatsapp_message, generate_content_with_retry
from google import genai
from google.genai.errors import APIError

async def test_live_connection():
    print("=== Test 1: Live Connection to gemini-3.5-flash ===")
    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)
    try:
        response = await generate_content_with_retry(
            client=client,
            model="gemini-3.5-flash",
            contents="ping",
            max_retries=2,
            base_delay=1.0,
            multiplier=2.0,
            fallback_model="gemini-3.1-flash-lite"
        )
        print("Success! Live response from Gemini:")
        print(response.text.strip())
        return True
    except Exception as e:
        print(f"Failed to connect: {e}")
        return False

async def test_fallback_behavior():
    print("\n=== Test 2: Simulating persistent 503 errors to trigger fallback ===")
    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key)
    
    original_generate = client.models.generate_content
    
    def mock_generate(model, contents, **kwargs):
        if model == "gemini-3.5-flash":
            print(f"[Mock] Simulating 503 for {model}")
            raise APIError(message="Service Unavailable", status_code=503)
        else:
            print(f"[Mock] Allowing call to pass for model: {model}")
            return original_generate(model=model, contents=contents, **kwargs)
            
    with patch.object(client.models, 'generate_content', side_effect=mock_generate):
        try:
            response = await generate_content_with_retry(
                client=client,
                model="gemini-3.5-flash",
                contents="ping",
                max_retries=1,
                base_delay=1.0,
                multiplier=1.0,
                fallback_model="gemini-3.1-flash-lite"
            )
            print("Success! Response from fallback model:")
            print(response.text.strip())
            return True
        except Exception as e:
            print(f"Fallback failed: {e}")
            return False

async def test_full_whatsapp_handle():
    print("\n=== Test 3: Testing handle_whatsapp_message end-to-end (mocked send) ===")
    with patch('app.services.whatsapp_agent.router.send_whatsapp_message') as mock_send:
        mock_send.return_value = None
        reply = await handle_whatsapp_message("What is the welfare loan policy?", "+254711111111")
        print("Completed handle_whatsapp_message run.")
        print(f"Generated reply: {reply}")
        mock_send.assert_called_once()
        print("send_whatsapp_message was called correctly.")
        return True

async def main():
    print("Starting Diagnostic Checks...\n")
    
    live_ok = await test_live_connection()
    fallback_ok = await test_fallback_behavior()
    full_ok = await test_full_whatsapp_handle()
    
    if live_ok and fallback_ok and full_ok:
        print("\nAll diagnostic tests passed successfully!")
        sys.exit(0)
    else:
        print("\nSome diagnostic tests failed.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
