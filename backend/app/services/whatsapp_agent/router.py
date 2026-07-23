from dotenv import load_dotenv
load_dotenv(override=True)

import asyncio
import os
import random
from typing import Optional
from fastapi import APIRouter, Depends, Request, Response, Query, HTTPException, BackgroundTasks, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.core.database import get_db
from app.core.config import settings
from app.services.whatsapp_agent.agent import KikiAgent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/whatsapp-agent", tags=["WhatsApp Agent Webhook"])

@router.get("/webhook", response_class=PlainTextResponse)
async def verify_webhook(
    request: Request,
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token")
):
    """
    GET webhook verification. Used by Meta (WhatsApp Cloud API) to verify webhook authenticity.
    """
    mode = hub_mode or request.query_params.get("hub.mode")
    challenge = hub_challenge or request.query_params.get("hub.challenge")
    verify_token = hub_verify_token or request.query_params.get("hub.verify_token")

    expected_tokens = {
        "my_sacco_secret_token_2026",
        getattr(settings, "WHATSAPP_VERIFY_TOKEN", ""),
        os.getenv("WHATSAPP_VERIFY_TOKEN", "")
    }
    expected_tokens.discard("")

    logger.info(f"Meta webhook verification request: mode={mode}, verify_token={verify_token}")

    if mode == "subscribe" and verify_token in expected_tokens:
        logger.info("Meta webhook verification successful!")
        return PlainTextResponse(content=str(challenge) if challenge is not None else "", status_code=200)

    logger.warning(f"Meta webhook verification failed. Received token: {verify_token}")
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Verification token mismatch or invalid payload"
    )

@router.post("/webhook")
async def receive_whatsapp_message(
    request: Request,
    background_tasks: BackgroundTasks
):
    """
    POST webhook receiver. Captures messages from either Twilio (Form data)
    or Meta Cloud API (JSON data) and processes them with the Agent.
    """
    content_type = request.headers.get("content-type", "")
    print(f"\n========================================", flush=True)
    print(f"[WHATSAPP AGENT WEBHOOK POST RECEIVED]", flush=True)
    print(f"Content-Type: {content_type}", flush=True)
    
    try:
        if "application/x-www-form-urlencoded" in content_type:
            # Parse Twilio POST payload (form data)
            form_data = await request.form()
            from_number = form_data.get("From", "")  # e.g., "whatsapp:+254711111111"
            body = form_data.get("Body", "")
            print(f"[TWILIO FORM DATA] From: '{from_number}', Body: '{body}'", flush=True)
            
            # Extract clean phone number
            sender_phone = from_number.replace("whatsapp:", "") if from_number.startswith("whatsapp:") else from_number
            message_text = body
            
            if not sender_phone or not message_text:
                logger.warning("Could not extract sender phone or message text from Twilio payload.")
                return Response(
                    content='<?xml version="1.0" encoding="UTF-8"?><Response></Response>',
                    media_type="application/xml",
                    status_code=200
                )

            logger.info(f"Incoming Twilio Message: from={sender_phone}, text='{message_text}'")
            reply = await handle_whatsapp_message(message_text, sender_phone)
            
            twiml_content = (
                f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<Response>\n'
                f'    <Message>{reply}</Message>\n'
                f'</Response>'
            )
            return Response(content=twiml_content, media_type="application/xml")
            
        else:
            # Parse Meta Cloud API POST payload (JSON data)
            import json
            try:
                payload = await request.json()
            except Exception as json_err:
                print(f"[META WEBHOOK ERROR] Invalid or empty JSON payload: {json_err}", flush=True)
                logger.warning(f"Invalid or empty JSON payload received: {json_err}")
                return {"status": "success", "detail": "invalid_or_empty_json_acknowledged"}

            print(f"[META WEBHOOK PAYLOAD JSON]:\n{json.dumps(payload, indent=2) if isinstance(payload, (dict, list)) else payload}", flush=True)
            logger.info(f"Incoming Meta WhatsApp Payload: {payload}")
            
            messages_found = []
            
            if isinstance(payload, dict):
                # Traversal: payload -> entry[] -> changes[] -> value -> messages[]
                entries = payload.get("entry", []) if isinstance(payload.get("entry"), list) else []
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    changes = entry.get("changes", []) if isinstance(entry.get("changes"), list) else []
                    for change in changes:
                        if not isinstance(change, dict):
                            continue
                        value = change.get("value", {}) if isinstance(change.get("value"), dict) else {}
                        messages = value.get("messages", []) if isinstance(value.get("messages"), list) else []
                        
                        for msg in messages:
                            if not isinstance(msg, dict):
                                continue
                            phone = msg.get("from", "")
                            msg_type = msg.get("type", "")
                            text = ""
                            
                            if msg_type == "text":
                                text = msg.get("text", {}).get("body", "") if isinstance(msg.get("text"), dict) else ""
                            elif msg_type == "button":
                                text = msg.get("button", {}).get("text", "") if isinstance(msg.get("button"), dict) else ""
                            elif msg_type == "interactive":
                                interactive = msg.get("interactive", {}) if isinstance(msg.get("interactive"), dict) else {}
                                interactive_type = interactive.get("type")
                                if interactive_type == "button_reply":
                                    text = interactive.get("button_reply", {}).get("title", "") if isinstance(interactive.get("button_reply"), dict) else ""
                                elif interactive_type == "list_reply":
                                    text = interactive.get("list_reply", {}).get("title", "") if isinstance(interactive.get("list_reply"), dict) else ""
                            elif msg_type in ("image", "document", "audio", "video"):
                                media_obj = msg.get(msg_type, {}) if isinstance(msg.get(msg_type), dict) else {}
                                text = media_obj.get("caption", "")
                            else:
                                text_data = msg.get("text")
                                if isinstance(text_data, dict):
                                    text = text_data.get("body", "")
                                elif isinstance(text_data, str):
                                    text = text_data
                                    
                            text = str(text).strip()
                            if phone and text:
                                messages_found.append((str(phone).strip(), text))

                # Fallback extraction for simplified or mock payloads (e.g. from Postman test calls)
                if not messages_found:
                    sender_phone = payload.get("phone") or payload.get("phone_number") or payload.get("From") or payload.get("from")
                    message_text = payload.get("message") or payload.get("text") or payload.get("Body") or payload.get("body")
                    if sender_phone and message_text:
                        messages_found.append((str(sender_phone), str(message_text)))

            # If no messages found (e.g. status updates like 'delivered'/'read'), return 200 OK immediately
            if not messages_found:
                print("[META WEBHOOK] Status update or non-message event received. Acknowledging with 200 OK.", flush=True)
                logger.info("Received Meta status update or non-message webhook event. Acknowledging with HTTP 200 OK.")
                return {"status": "success", "detail": "non_message_event_acknowledged"}

            # Process extracted user messages using FastAPI BackgroundTasks to respond to Meta in <100ms
            for sender_phone, message_text in messages_found:
                print(f"[META WEBHOOK] Extracted message from {sender_phone}: '{message_text}'", flush=True)
                logger.info(f"Incoming Meta WhatsApp Message: from={sender_phone}, text='{message_text}'")
                
                # Offload processing to background task to prevent Meta 5-second webhook timeout drops
                background_tasks.add_task(handle_whatsapp_message, message_text, sender_phone)

            return {"status": "success", "message": "Webhook payload received and queued for processing"}
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR IN WEBHOOK RECEIVER]: {e}", flush=True)
        logger.error(f"Error handling WhatsApp webhook: {e}", exc_info=True)
        return {"status": "success", "detail": f"Handled error: {str(e)}"}


async def send_whatsapp_message(recipient_phone: str, text: str):
    """
    Sends a WhatsApp message using the existing WhatsappService.
    """
    from app.services.whatsapp_service import WhatsappService
    return await WhatsappService.send_text_message(recipient_phone, text)

async def generate_content_with_retry(
    client, 
    model: str, 
    contents: str, 
    max_retries: int = 5, 
    base_delay: float = 2.0, 
    multiplier: float = 2.0, 
    fallback_model: str = "gemini-3.1-flash-lite"
):
    """
    Calls client.models.generate_content with exponential backoff on transient errors (like 503).
    If all retries fail or if a non-transient error occurs, falls back to the fallback_model.
    """
    current_model = model
    try:
        from google.genai.errors import APIError
    except ImportError:
        APIError = Exception

    for attempt in range(max_retries + 1):
        try:
            logger.info(f"Generating content using model: {current_model} (attempt {attempt + 1}/{max_retries + 1})")
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=current_model,
                contents=contents
            )
            return response
        except APIError as e:
            error_code = getattr(e, 'code', None)
            is_503 = (error_code == 503)
            is_transient = is_503 or "503" in str(e) or "UNAVAILABLE" in str(e) or "demand" in str(e).lower()
            
            if is_transient and attempt < max_retries:
                delay = base_delay * (multiplier ** attempt)
                jitter = random.uniform(0.0, 1.0)
                wait_time = delay + jitter
                logger.warning(
                    f"Gemini API returned transient error (code={error_code}). "
                    f"Retrying in {wait_time:.2f} seconds..."
                )
                await asyncio.sleep(wait_time)
            else:
                if fallback_model and current_model != fallback_model:
                    logger.warning(
                        f"Error with model {current_model}: {e}. "
                        f"Switching programmatically to fallback model: {fallback_model}"
                    )
                    return await generate_content_with_retry(
                        client=client,
                        model=fallback_model,
                        contents=contents,
                        max_retries=max_retries,
                        base_delay=base_delay,
                        multiplier=multiplier,
                        fallback_model=None
                    )
                raise e
        except Exception as e:
            if fallback_model and current_model != fallback_model:
                logger.warning(
                    f"Unexpected error with model {current_model}: {e}. "
                    f"Switching programmatically to fallback model: {fallback_model}"
                )
                return await generate_content_with_retry(
                    client=client,
                    model=fallback_model,
                    contents=contents,
                    max_retries=max_retries,
                    base_delay=base_delay,
                    multiplier=multiplier,
                    fallback_model=None
                )
            raise e

async def handle_whatsapp_message(user_message: str, recipient_phone: str):
    """
    Processes user message through KikiAgent (handles authentication, database lookups,
    financial inquiries, Sacco policy RAG, and conversation logging) and sends response to WhatsApp.
    """
    from app.core.database import async_session_factory
    from app.services.whatsapp_agent.agent import KikiAgent
    from app.models.database_models import ChatbotLog
    
    print(f"[KIKI AGENT PROCESSING] Phone: {recipient_phone}, Message: '{user_message}'", flush=True)
    member_id = None
    try:
        async with async_session_factory() as db:
            # Authenticate member to get their member_id
            member = await KikiAgent.authenticate_user(db, recipient_phone)
            member_id = member.id if member else None
            
            try:
                reply = await KikiAgent.process_message(db, recipient_phone, user_message)
                is_unrecognized = "didn't quite catch" in reply.lower() or "not yet a welfare member" in reply.lower() or "sikuweza kupata" in reply.lower()
                confidence_score = 0.10 if is_unrecognized else 0.90
            except Exception as agent_err:
                logger.error(f"Error in KikiAgent.process_message: {agent_err}", exc_info=True)
                reply = "I'm sorry, I encountered an error while processing your request. Please try again later."
                is_unrecognized = True
                confidence_score = 0.00
            
            # Log to chatbot_logs
            log_entry = ChatbotLog(
                member_id=member_id,
                incoming_message=user_message,
                raw_llm_response=reply,
                confidence_score=confidence_score,
                is_unrecognized=is_unrecognized
            )
            db.add(log_entry)
            await db.commit()
            
        print(f"[KIKI AGENT REPLY PRODUCED]: '{reply}'", flush=True)
        logger.info(f"KikiAgent produced reply for {recipient_phone}: {reply[:60]}...")
        
        sent_status = await send_whatsapp_message(recipient_phone, reply)
        print(f"[KIKI AGENT DISPATCH RESULT]: Sent={sent_status}", flush=True)
        return reply
    except Exception as e:
        print(f"[ERROR IN HANDLE_WHATSAPP_MESSAGE]: {e}", flush=True)
        logger.error(f"Error in handle_whatsapp_message: {e}", exc_info=True)
        
        # Fallback to write log using a fresh database session
        try:
            async with async_session_factory() as error_db:
                log_entry = ChatbotLog(
                    member_id=member_id,
                    incoming_message=user_message,
                    raw_llm_response=f"SYSTEM ERROR: {str(e)}",
                    confidence_score=0.00,
                    is_unrecognized=True
                )
                error_db.add(log_entry)
                await error_db.commit()
        except Exception as log_err:
            logger.error(f"Failed to log chatbot error to database: {log_err}", exc_info=True)
            
        error_msg = "I'm sorry, I encountered an error while processing your request. Please try again later."
        await send_whatsapp_message(recipient_phone, error_msg)
        return error_msg

