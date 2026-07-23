from fastapi import APIRouter, Depends, HTTPException, status, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from app.core.database import get_db
from app.core.config import settings
from app.services.whatsapp_service import WhatsappService
from app.services.kiki_agent import KikiAgent

from typing import Optional

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Webhook API"])

@router.get("/webhook")
async def verify_webhook(
    request: Request,
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token")
):
    """
    GET verification endpoint required by Meta to validate webhook ownership.
    """
    mode = hub_mode or request.query_params.get("hub.mode")
    challenge = hub_challenge or request.query_params.get("hub.challenge")
    token = hub_verify_token or request.query_params.get("hub.verify_token")

    res_challenge = WhatsappService.verify_webhook_token(mode, token, challenge)
    if res_challenge is not None:
        # Return raw challenge text with status 200
        return Response(content=str(res_challenge), media_type="text/plain", status_code=200)
        
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Verification token mismatch or invalid payload"
    )

@router.post("/webhook")
async def receive_whatsapp_message(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    POST webhook receiver. Captures member messages, feeds them to Kiki AI Agent,
    and returns replies over the Meta Cloud API.
    """
    import json
    import os
    from app.core.database import async_session_factory
    from app.models.database_models import Member, ChatbotLog
    from sqlalchemy import select

    print(f"\n========================================", flush=True)
    print(f"[API V1 WHATSAPP WEBHOOK POST RECEIVED]", flush=True)
    
    # Meta signature verification
    signature = request.headers.get("X-Hub-Signature-256", "")
    body_bytes = await request.body()
    
    # Secure validation
    # If app secret is configured in env, assert signature matches
    app_secret = os.environ.get("WHATSAPP_APP_SECRET", "")
    if app_secret and not WhatsappService.verify_signature(body_bytes, signature, app_secret):
        print("[API V1 WHATSAPP WEBHOOK] Rejected invalid WhatsApp Webhook signature.", flush=True)
        logger.warning("Rejected invalid WhatsApp Webhook signature.")
        raise HTTPException(status_code=401, detail="Invalid request signature")

    payload = await request.json()
    print(f"[API V1 WHATSAPP PAYLOAD JSON]:\n{json.dumps(payload, indent=2)}", flush=True)
    parsed_msg = WhatsappService.parse_incoming_message(payload)
    
    if parsed_msg:
        sender_phone = parsed_msg["phone_number"]
        message_text = parsed_msg["text"]
        print(f"[API V1 WHATSAPP] Extracted message from {sender_phone}: '{message_text}'", flush=True)
        logger.info(f"WhatsApp Message from {sender_phone}: {message_text}")
        
        member_id = None
        try:
            # Load member context
            member_q = await db.execute(select(Member).filter(Member.phone_number == sender_phone.strip()))
            member = member_q.scalars().first()
            member_id = member.id if member else None
            
            try:
                # Process query with AI Agent (loads context, RAG search, intent routing)
                reply_text = await KikiAgent.process_member_chat(db, sender_phone, message_text)
                is_unrecognized = "didn't quite catch" in reply_text.lower() or "not yet a welfare member" in reply_text.lower() or "sikuweza kupata" in reply_text.lower()
                confidence_score = 0.10 if is_unrecognized else 0.90
            except Exception as agent_err:
                logger.error(f"Error in KikiAgent.process_member_chat: {agent_err}", exc_info=True)
                reply_text = "I'm sorry, I encountered an error while processing your request. Please try again later."
                is_unrecognized = True
                confidence_score = 0.00

            # Log to chatbot_logs
            log_entry = ChatbotLog(
                member_id=member_id,
                incoming_message=message_text,
                raw_llm_response=reply_text,
                confidence_score=confidence_score,
                is_unrecognized=is_unrecognized
            )
            db.add(log_entry)
            await db.flush()
            
            # Send reply message back to member
            await WhatsappService.send_text_message(sender_phone, reply_text)
        except Exception as e:
            logger.error(f"Error in webhook database transaction: {e}", exc_info=True)
            # Rollback current transaction
            await db.rollback()
            
            # Fallback to write log using a fresh database session
            try:
                async with async_session_factory() as error_db:
                    log_entry = ChatbotLog(
                        member_id=member_id,
                        incoming_message=message_text,
                        raw_llm_response=f"SYSTEM ERROR: {str(e)}",
                        confidence_score=0.00,
                        is_unrecognized=True
                    )
                    error_db.add(log_entry)
                    await error_db.commit()
            except Exception as log_err:
                logger.error(f"Failed to log webhook error to database: {log_err}", exc_info=True)
                
            error_msg = "I'm sorry, I encountered an error while processing your request. Please try again later."
            await WhatsappService.send_text_message(sender_phone, error_msg)
    else:
        print("[API V1 WHATSAPP] Non-message webhook payload or status update received.", flush=True)
        
    return {"status": "success"}

import os
