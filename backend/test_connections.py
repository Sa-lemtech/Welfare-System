import os
import sys
import requests
from dotenv import load_dotenv
from google import genai

# Try to import APIError from google-genai
try:
    from google.genai.errors import APIError
except ImportError:
    APIError = Exception

# Load environment variables from .env file
load_dotenv()

def run_gemini_test():
    print("=== Gemini Connection Test ===")
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not gemini_api_key:
        print("ERROR: GEMINI_API_KEY not found in environment.")
        return False
        
    try:
        # Initialize Google GenAI client
        client = genai.Client(api_key=gemini_api_key)
        
        # Send simple prompt to gemini-3.5-flash
        print("Sending prompt 'Hello, are you online?' to gemini-3.5-flash model...")
        response = client.models.generate_content(
            model="gemini-3.5-flash",
            contents="Hello, are you online?"
        )
        
        print("Gemini response:")
        print(response.text)
        print("Gemini connection test passed!\n")
        return True
    except APIError as e:
        print(f"Gemini API Error: {e}")
        return False
    except Exception as e:
        print(f"Failed to connect to Gemini: {e}")
        return False

def send_whatsapp_message(recipient_phone: str, text: str, token: str, phone_number_id: str) -> requests.Response:
    """
    Sends a standard text message response to WhatsApp member using requests library.
    """
    url = f"https://graph.facebook.com/v19.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_phone,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": text
        }
    }
    # Send request using requests library
    response = requests.post(url, json=payload, headers=headers)
    return response

def run_whatsapp_test():
    print("=== WhatsApp Connection Test ===")
    token = os.getenv("WHATSAPP_TOKEN")
    phone_number_id = os.getenv("PHONE_NUMBER_ID") or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    
    if not token:
        print("ERROR: WHATSAPP_TOKEN not found in environment.")
        return False
    if not phone_number_id:
        print("ERROR: PHONE_NUMBER_ID (or WHATSAPP_PHONE_NUMBER_ID) not found in environment.")
        return False
        
    recipient = os.getenv("VERIFIED_RECIPIENT") or os.getenv("RECIPIENT_PHONE")
    if not recipient:
        print("Verified recipient phone number not found in environment (VERIFIED_RECIPIENT or RECIPIENT_PHONE).")
        try:
            recipient = input("Please enter your verified recipient phone number (e.g. +254712345678): ").strip()
        except KeyboardInterrupt:
            print("\nTest cancelled by user.")
            return False
            
    if not recipient:
        print("ERROR: Recipient phone number is required to run WhatsApp test.")
        return False
        
    try:
        print(f"Sending test WhatsApp message to {recipient} via Phone Number ID {phone_number_id}...")
        response = send_whatsapp_message(
            recipient_phone=recipient,
            text="Test message from Welfare SACCO Kiki Agent connection test.",
            token=token,
            phone_number_id=phone_number_id
        )
        
        print(f"Response Status Code: {response.status_code}")
        try:
            json_response = response.json()
            print("Response JSON:")
            print(json_response)
        except Exception:
            print(f"Response Text: {response.text}")
            
        if response.status_code in [200, 201]:
            print("WhatsApp connection test passed!\n")
            return True
        else:
            print("WhatsApp connection test failed (Non-200 status code).\n")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"HTTP/Connection Error occurred: {e}")
        return False
    except Exception as e:
        print(f"WhatsApp test failed: {e}")
        return False

if __name__ == "__main__":
    print("Starting Kiki Connection Tests...\n")
    gemini_ok = run_gemini_test()
    print("-" * 40)
    whatsapp_ok = run_whatsapp_test()
    
    if gemini_ok and whatsapp_ok:
        print("All Kiki connection tests completed successfully!")
        sys.exit(0)
    else:
        print("Some connection tests failed. Please check your credentials and network configuration.")
        sys.exit(1)
