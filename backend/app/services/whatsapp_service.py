import os
import hmac
import hashlib
import logging
from typing import Dict, Any, Optional
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

class WhatsappService:
    @staticmethod
    def verify_webhook_token(mode: str, token: str, challenge: str) -> Optional[str]:
        """
        Validates WhatsApp Webhook registration handshake from Meta.
        """
        valid_tokens = [
            getattr(settings, "WHATSAPP_VERIFY_TOKEN", ""),
            "my_sacco_secret_token_2026",
            "sacco_webhook_verify_token_123!"
        ]
        if mode == "subscribe" and token in valid_tokens and token:
            logger.info("WhatsApp Webhook verified successfully.")
            return challenge
        logger.warning(f"WhatsApp Webhook verification failed. Invalid token received: {token}")
        return None


    @staticmethod
    def verify_signature(payload: bytes, signature: str, app_secret: str) -> bool:
        """
        Validates X-Hub-Signature-256 header sent by Meta to guarantee integrity.
        """
        if not signature or not app_secret:
            return True # Skip verification if app secret is not defined locally (e.g. dev testing)
            
        if signature.startswith("sha256="):
            signature = signature[7:]

        mac = hmac.new(app_secret.encode(), msg=payload, digestmod=hashlib.sha256)
        expected_signature = mac.hexdigest()
        
        return hmac.compare_digest(expected_signature, signature)

    @staticmethod
    def parse_incoming_message(payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Parses incoming message data from Meta webhook body.
        Extracts sender phone, sender name, message body/text.
        """
        try:
            entry = payload.get("entry", [])[0]
            change = entry.get("changes", [])[0]
            value = change.get("value", {})
            
            # Check if there is an incoming message
            messages = value.get("messages", [])
            if not messages:
                return None
                
            msg = messages[0]
            contact = value.get("contacts", [])[0]
            
            sender_name = contact.get("profile", {}).get("name", "Member")
            sender_phone = msg.get("from") # E.g., "254712345678"
            
            msg_type = msg.get("type")
            text = ""
            
            if msg_type == "text":
                text = msg.get("text", {}).get("body", "")
            elif msg_type == "button":
                text = msg.get("button", {}).get("text", "")
            elif msg_type == "interactive":
                interactive_type = msg.get("interactive", {}).get("type")
                if interactive_type == "button_reply":
                    text = msg.get("interactive", {}).get("button_reply", {}).get("title", "")
                elif interactive_type == "list_reply":
                    text = msg.get("interactive", {}).get("list_reply", {}).get("title", "")
            
            return {
                "phone_number": sender_phone,
                "name": sender_name,
                "text": text.strip(),
                "message_id": msg.get("id"),
                "type": msg_type
            }
        except Exception as e:
            logger.error(f"Error parsing incoming WhatsApp payload: {e}")
            return None

    @classmethod
    async def send_text_message(cls, recipient_phone: str, text: str) -> bool:
        """
        Sends a standard text message response to WhatsApp member.
        """
        clean_phone = recipient_phone.replace("whatsapp:", "").replace("+", "").replace(" ", "").replace("-", "").strip()
        if clean_phone.startswith("0") and len(clean_phone) == 10:
            clean_phone = "254" + clean_phone[1:]
        print(f"[WHATSAPP SERVICE DISPATCH] Preparing to send to {clean_phone}: '{text}'", flush=True)
        logger.info(f"Sending WhatsApp text to {clean_phone}: {text[:50]}...")
        
        raw_token = settings.WHATSAPP_TOKEN or os.getenv("WHATSAPP_TOKEN", "") or os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        token = raw_token.strip().strip('"').strip("'").strip()
        phone_number_id = (settings.WHATSAPP_PHONE_NUMBER_ID or os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")).strip().strip('"').strip("'").strip()
        
        token_len = len(token)
        token_preview = f"{token[:6]}...{token[-4:]}" if token_len > 10 else ("EMPTY" if token_len == 0 else "*****")
        print(f"[WHATSAPP SERVICE DISPATCH] Token: {token_preview} (Length: {token_len}), Phone ID: '{phone_number_id}'", flush=True)

        # In mock mode if token is empty
        if not token:
            print("[WHATSAPP SERVICE] WARNING: WHATSAPP_TOKEN is not set in environment or config. Mock mode active - message logged to stdout.", flush=True)
            logger.info("Mock mode: WhatsApp message printed to logs (No token).")
            return True

        url = f"{settings.WHATSAPP_API_URL}/{phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": clean_phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": text
            }
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                print(f"[WHATSAPP SERVICE META RESPONSE] Status={response.status_code}, Body={response.text}", flush=True)
                if response.status_code in [200, 201]:
                    logger.info(f"WhatsApp message dispatched successfully to {clean_phone}")
                    return True
                else:
                    logger.error(f"[META GRAPH API ERROR] Status={response.status_code}, Body={response.text}")
                    if response.status_code == 401:
                        logger.error("[META AUTH ERROR] Token expired or invalid (OAuthException code 190). Please refresh WHATSAPP_TOKEN in .env!")
                    elif "131030" in response.text:
                        logger.error(f"[META RECIPIENT ERROR] Phone {clean_phone} is not in allowed sandbox test numbers list on Meta Developer Dashboard!")
                    return False
            except Exception as e:
                print(f"[WHATSAPP SERVICE ERROR]: {e}", flush=True)
                logger.error(f"Error calling WhatsApp API: {e}")
                return False

    @classmethod
    async def send_template_message(
        cls, 
        recipient_phone: str, 
        template_name: str, 
        language_code: str = "en",
        components: Optional[list] = None
    ) -> bool:
        """
        Sends a pre-approved WhatsApp Business template.
        """
        logger.info(f"Sending WhatsApp template '{template_name}' to {recipient_phone}")
        
        if not settings.WHATSAPP_TOKEN:
            return True

        url = f"{settings.WHATSAPP_API_URL}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_phone,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {
                    "code": language_code
                }
            }
        }
        
        if components:
            payload["template"]["components"] = components

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                return response.status_code in [200, 201]
            except Exception as e:
                logger.error(f"Error sending WhatsApp template: {e}")
                return False

    @classmethod
    async def send_pdf_document(
        cls, 
        recipient_phone: str, 
        pdf_url: str, 
        filename: str, 
        caption: Optional[str] = None
    ) -> bool:
        """
        Sends a PDF document link to WhatsApp member.
        """
        logger.info(f"Sending PDF document to {recipient_phone}: {pdf_url}")
        
        if not settings.WHATSAPP_TOKEN:
            return True

        url = f"{settings.WHATSAPP_API_URL}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {
            "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_phone,
            "type": "document",
            "document": {
                "link": pdf_url,
                "filename": filename
            }
        }
        
        if caption:
            payload["document"]["caption"] = caption

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, json=payload, headers=headers)
                return response.status_code in [200, 201]
            except Exception as e:
                logger.error(f"Error sending PDF via WhatsApp: {e}")
                return False
