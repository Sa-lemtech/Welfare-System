import os
from dotenv import load_dotenv, find_dotenv

print("=== Environment Debugger ===")
# Find .env path
env_path = find_dotenv()
print(f"Detected .env file path: {env_path}")

# Load .env
loaded = load_dotenv(env_path)
print(f"load_dotenv() success status: {loaded}")

# Get GEMINI_API_KEY
key = os.getenv("GEMINI_API_KEY")
if key:
    print(f"GEMINI_API_KEY is loaded.")
    print(f"Length of key: {len(key)}")
    print(f"First 4 characters: {repr(key[:4])}")
    print(f"Last 4 characters: {repr(key[-4:])}")
else:
    print("GEMINI_API_KEY is not loaded (None).")
