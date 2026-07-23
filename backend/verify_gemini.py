import os
import sys
from dotenv import load_dotenv

# Load variables from .env
load_dotenv(override=True)

def test_new_sdk(api_key):
    try:
        from google import genai
        print("Attempting to connect using new google-genai SDK...")
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model='gemini-3.5-flash',
            contents='ping'
        )
        if response and response.text:
            print("Connection Successful")
            print(f"Response: {response.text.strip()}")
            return True
        else:
            print("Connection Failed: Received empty response.")
            return False
    except ImportError:
        print("New google-genai SDK not available for import.")
        return False
    except Exception as e:
        print(f"Connection Failed: {e}")
        return False

def test_legacy_sdk(api_key):
    try:
        import google.generativeai as legacy_genai
        print("Attempting to connect using legacy google-generativeai SDK...")
        legacy_genai.configure(api_key=api_key)
        model = legacy_genai.GenerativeModel('gemini-1.5-flash')
        response = model.generate_content('ping')
        if response and response.text:
            print("Connection Successful")
            print(f"Response: {response.text.strip()}")
            return True
        else:
            print("Connection Failed: Received empty response.")
            return False
    except ImportError:
        print("Legacy google-generativeai SDK not available for import.")
        return False
    except Exception as e:
        print(f"Connection Failed: {e}")
        return False

if __name__ == "__main__":
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not gemini_api_key:
        print("Connection Failed: GEMINI_API_KEY not found in environment.")
        sys.exit(1)

    print("Starting Gemini Connection Verification...\n")
    
    # Try testing the new SDK first
    success = test_new_sdk(gemini_api_key)
    
    # If the new SDK test did not succeed (either due to missing import or API failure),
    # try the legacy SDK
    if not success:
        print("\n" + "="*40 + "\n")
        success = test_legacy_sdk(gemini_api_key)
        
    if success:
        sys.exit(0)
    else:
        print("\nAll connection attempts failed. Please verify your API key and network connection.")
        sys.exit(1)
