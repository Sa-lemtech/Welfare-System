import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
from uuid import UUID

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.database_models import ChatbotLog, User
from app.schemas.schemas import ChatbotLogResponse, ChatbotLogUpdate, ChatbotSimulateRequest
from fastapi.responses import PlainTextResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chatbot", tags=["Chatbot Tuning API"])

@router.get("/logs", response_model=List[ChatbotLogResponse])
async def get_chatbot_logs(
    is_unrecognized: bool = True,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Retrieves chatbot logs, optionally filtered by whether they were unrecognized by Kiki.
    """
    try:
        q = select(ChatbotLog).filter(ChatbotLog.is_unrecognized == is_unrecognized).order_by(ChatbotLog.created_at.desc())
        res = await db.execute(q)
        return res.scalars().all()
    except Exception as e:
        logger.error(f"Error retrieving chatbot logs (is_unrecognized={is_unrecognized}): {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve chatbot logs from the database."
        )

@router.post("/logs/{log_id}/map", response_model=ChatbotLogResponse)
async def map_chatbot_intent(
    log_id: UUID,
    payload: ChatbotLogUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Maps an unrecognized message phrase to a hardcoded logic intent.
    """
    try:
        q = select(ChatbotLog).filter(ChatbotLog.id == log_id)
        res = await db.execute(q)
        log_entry = res.scalars().first()
        if not log_entry:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Chatbot log entry not found."
            )
            
        log_entry.mapped_intent = payload.mapped_intent
        log_entry.is_unrecognized = False # Once mapped, it's resolved
        
        await db.commit()
        await db.refresh(log_entry)
        logger.info(f"Successfully mapped chatbot log {log_id} to intent {payload.mapped_intent}")
        return log_entry
    except HTTPException as http_ex:
        raise http_ex
    except Exception as e:
        await db.rollback()
        logger.error(f"Error mapping chatbot intent for log_id {log_id} to {payload.mapped_intent}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save intent mapping to the database."
        )

@router.post("/simulate", response_class=PlainTextResponse)
async def simulate_chatbot_interaction(
    payload: ChatbotSimulateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Simulates a message from a member, passes it through Kiki AI Agent,
    logs the interaction, and returns the response string directly in the body.
    """
    from app.services.whatsapp_agent.agent import KikiAgent as AgentV2
    from app.core.database import async_session_factory
    
    sender_phone = payload.phone.strip()
    message_text = payload.message
    
    member_id = None
    try:
        # Resolve member context
        member = await AgentV2.authenticate_user(db, sender_phone)
        member_id = member.id if member else None
        
        try:
            # Process query with AI Agent
            reply_text = await AgentV2.process_message(db, sender_phone, message_text)
            is_unrecognized = "didn't quite catch" in reply_text.lower() or "not yet a welfare member" in reply_text.lower() or "sikuweza kupata" in reply_text.lower()
            confidence_score = 0.10 if is_unrecognized else 0.90
        except Exception as agent_err:
            logger.error(f"Error in Agent process_message during simulation: {agent_err}", exc_info=True)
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
        
        return PlainTextResponse(content=reply_text)
    except Exception as e:
        logger.error(f"Error in simulate_chatbot_interaction: {e}", exc_info=True)
        # Rollback the request transaction since it failed
        await db.rollback()
        
        # Fallback log write in fresh connection session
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
            logger.error(f"Failed to log simulation system error to database: {log_err}", exc_info=True)
            
        return PlainTextResponse(content=f"SYSTEM ERROR: {str(e)}", status_code=500)
