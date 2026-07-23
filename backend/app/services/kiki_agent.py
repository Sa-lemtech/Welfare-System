import logging
import json
from decimal import Decimal
from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.database_models import Member, Loan, DeviceInstallment, PolicyDocument, AIConversation, ChatbotLog
from app.services.ledger_engine import LedgerEngine
from app.services.loan_engine import LoanEngine
from app.services.device_service import DeviceService
from app.services.whatsapp_service import WhatsappService

logger = logging.getLogger(__name__)

class KikiAgent:
    @classmethod
    async def get_embedding(cls, text: str) -> List[float]:
        """
        Generates text embedding vector using OpenAI or Gemini API.
        """
        # In mock/development mode if no keys exist
        if not settings.OPENAI_API_KEY and not settings.GEMINI_API_KEY:
            # Return dummy 1536-dim vector for Pgvector testing
            return [0.01] * settings.VECTOR_DB_DIMENSION

        if settings.AI_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            try:
                response = await client.embeddings.create(
                    input=[text],
                    model="text-embedding-3-small"
                )
                return response.data[0].embedding
            except Exception as e:
                logger.error(f"OpenAI embedding generation failed: {e}")
                raise
        elif settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            try:
                from google import genai
                client = genai.Client(api_key=settings.GEMINI_API_KEY)
                res = client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=text
                )
                emb = None
                if hasattr(res, 'embedding') and res.embedding:
                    emb = res.embedding.values
                elif hasattr(res, 'embeddings') and res.embeddings:
                    emb = res.embeddings[0].values
                if emb:
                    if len(emb) > settings.VECTOR_DB_DIMENSION:
                        return list(emb[:settings.VECTOR_DB_DIMENSION])
                    elif len(emb) < settings.VECTOR_DB_DIMENSION:
                        return list(emb) + [0.0] * (settings.VECTOR_DB_DIMENSION - len(emb))
                    return list(emb)
            except Exception as e:
                logger.warning(f"New Gemini SDK embedding failed ({e}), trying legacy SDK...")
                try:
                    import google.generativeai as legacy_genai
                    legacy_genai.configure(api_key=settings.GEMINI_API_KEY)
                    response = legacy_genai.embed_content(
                        model="models/gemini-embedding-001",
                        content=text
                    )
                    emb = response['embedding']
                    if len(emb) > settings.VECTOR_DB_DIMENSION:
                        return list(emb[:settings.VECTOR_DB_DIMENSION])
                    elif len(emb) < settings.VECTOR_DB_DIMENSION:
                        return list(emb) + [0.0] * (settings.VECTOR_DB_DIMENSION - len(emb))
                    return list(emb)
                except Exception as legacy_e:
                    logger.error(f"Gemini embedding generation failed: {legacy_e}")
                    # Return dummy vector as fallback instead of crashing RAG
                    return [0.01] * settings.VECTOR_DB_DIMENSION

        return [0.01] * settings.VECTOR_DB_DIMENSION

    @classmethod
    async def generate_completion(cls, system_prompt: str, user_prompt: str) -> str:
        """
        Generates LLM text response using OpenAI or Gemini API.
        """
        if not settings.OPENAI_API_KEY and not settings.GEMINI_API_KEY:
            return "Kiki AI is currently in offline/mock mode. Please contact the administrator to set API keys."

        if settings.AI_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            try:
                response = await client.chat.completions.create(
                    model=settings.AI_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.2
                )
                return response.choices[0].message.content
            except Exception as e:
                logger.error(f"OpenAI completion failed: {e}")
                return "I encountered a technical issue while generating your response. Please try again later."
        elif settings.AI_PROVIDER == "gemini" and settings.GEMINI_API_KEY:
            try:
                from google import genai
                client = genai.Client(api_key=settings.GEMINI_API_KEY)
                full_prompt = f"{system_prompt}\n\nUser Question:\n{user_prompt}"
                response = client.models.generate_content(
                    model="gemini-3.5-flash",
                    contents=full_prompt
                )
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                logger.warning(f"New Gemini SDK completion failed ({e}), trying legacy SDK...")
                try:
                    import google.generativeai as legacy_genai
                    legacy_genai.configure(api_key=settings.GEMINI_API_KEY)
                    model = legacy_genai.GenerativeModel(
                        model_name="gemini-1.5-flash",
                        system_instruction=system_prompt
                    )
                    response = model.generate_content(
                        user_prompt,
                        generation_config=legacy_genai.types.GenerationConfig(temperature=0.2)
                    )
                    return response.text
                except Exception as legacy_e:
                    logger.error(f"Gemini completion failed: {legacy_e}")
                    return "I encountered a technical issue while processing your request via Gemini. Please try again shortly."

        return "No active AI provider configured."

    @classmethod
    async def process_member_chat(cls, db: AsyncSession, phone_number: str, message_text: str) -> str:
        """
        Main entry point for incoming member WhatsApp messages.
        Resolves context, runs intent matching, and generates responses.
        """
        # Clean phone number
        phone_number = phone_number.strip()
        
        # Load member context
        member_q = await db.execute(select(Member).filter(Member.phone_number == phone_number))
        member = member_q.scalars().first()
        
        if not member:
            return "Welcome to our Welfare Sacco. It looks like your number is not registered on our system. Please reach out to our office to register."

        if member.status != "APPROVED":
            return f"Welcome {member.full_name}. Your membership application status is currently: {member.status}. You will receive a WhatsApp alert once it is fully approved."

        # 1. Check database manual overrides
        mapping_q = await db.execute(
            select(ChatbotLog)
            .filter(ChatbotLog.incoming_message.ilike(message_text.strip()))
            .filter(ChatbotLog.mapped_intent.isnot(None))
            .limit(1)
        )
        mapping = mapping_q.scalars().first()
        if mapping:
            intent = mapping.mapped_intent
        else:
            # Detect intent using quick heuristic matching (fast UX) before fallback to LLM
            intent = cls._detect_static_intent(message_text)
        
        # Normalize intent names mapped from DB overrides
        if intent:
            if intent == "INTENT_CHECK_SAVINGS":
                intent = "SAVINGS_BALANCE"
            elif intent == "INTENT_LOAN_ELIGIBILITY":
                intent = "LOAN_ELIGIBILITY"
            elif intent == "INTENT_DEVICE_STATUS":
                intent = "DEVICE_STATUS"

        if intent == "SAVINGS_BALANCE":
            balance = await LedgerEngine.get_member_savings_balance(db, member.id)
            return f"Hello {member.full_name},\n\nYour current Welfare Savings / Contributions balance is *KES {balance:,.2f}*."

        elif intent == "LOAN_ELIGIBILITY":
            savings, limit = await LoanEngine.get_eligibility(db, member.id)
            return (
                f"Hello {member.full_name},\n\n"
                f"Your savings: *KES {savings:,.2f}*\n"
                f"Maximum Loan Eligibility: *KES {limit:,.2f}* (3x savings)\n\n"
                f"To apply for a loan, you can message: 'Apply loan [amount] for [months] months'."
            )

        elif intent == "LOAN_STATUS":
            loans_q = await db.execute(
                select(Loan).filter(Loan.member_id == member.id, Loan.status.in_(["ACTIVE", "OVERDUE"]))
            )
            active_loans = loans_q.scalars().all()
            if not active_loans:
                return f"Hello {member.full_name}, you do not have any active loans at the moment."
            
            lines = [f"Hello {member.full_name}, here is your loan status:"]
            for l in active_loans:
                lines.append(
                    f"\n• *Loan ID*: {str(l.id)[:8].upper()}\n"
                    f"  Principal: KES {l.principal_amount:,.2f}\n"
                    f"  Outstanding Principal: *KES {l.outstanding_principal:,.2f}*\n"
                    f"  Outstanding Interest: *KES {l.outstanding_interest:,.2f}*\n"
                    f"  Due Date: {l.due_date.strftime('%Y-%m-%d') if l.due_date else 'N/A'}\n"
                    f"  Status: *{l.status}*"
                )
            return "\n".join(lines)

        elif intent == "DEVICE_STATUS":
            dev_q = await db.execute(select(DeviceInstallment).filter(DeviceInstallment.member_id == member.id))
            devices = dev_q.scalars().all()
            if not devices:
                return f"Hello {member.full_name}, you do not have any active device financing contracts."
            
            lines = [f"Hello {member.full_name}, here is your device financing status:"]
            for d in devices:
                lines.append(
                    f"\n• *{d.device_type}* (IMEI: {d.imei})\n"
                    f"  Total Cost: KES {d.total_cost:,.2f}\n"
                    f"  Outstanding Balance: *KES {d.outstanding_balance:,.2f}*\n"
                    f"  Monthly Installment: KES {d.monthly_installment:,.2f}\n"
                    f"  Arrears: *KES {d.arrears:,.2f}*\n"
                    f"  Lock Status: *{d.lock_status}*"
                )
            return "\n".join(lines)

        elif intent == "GENERATE_STATEMENT":
            # In a real app, this triggers a celery background job:
            # generate_statement_task.delay(member.id)
            # For immediate visual response we will notify the user:
            return (
                f"Hello {member.full_name},\n\n"
                f"I have received your statement request. Our system is generating your PDF statement. "
                f"It will be sent directly to your WhatsApp in a moment!"
            )

        # Apply Loan intent pattern check
        loan_application_data = cls._parse_loan_application_text(message_text)
        if loan_application_data or intent == "INTENT_APPLY_LOAN":
            if loan_application_data:
                amount, duration = loan_application_data
                try:
                    loan = await LoanEngine.apply_for_loan(db, member.id, amount, duration)
                    # Automatically trigger Celery risk scoring task in background
                    # run_risk_scoring_task.delay(loan.id)
                    return (
                        f"Thank you {member.full_name}. Your loan application of *KES {amount:,.2f}* "
                        f"for {duration} months has been submitted successfully.\n\n"
                        f"Loan Reference: *{str(loan.id)[:8].upper()}*\n"
                        f"Status: *PENDING REVIEW*\n\n"
                        f"Our loan officer will review the AI risk assessment report and notify you shortly."
                    )
                except Exception as e:
                    return f"Failed to submit loan request: {str(e)}"
            else:
                return (
                    f"Hello {member.full_name},\n\n"
                    f"To apply for a loan, please send a message like: 'Apply loan [amount] for [months] months' (e.g. *Apply loan 10000 for 6 months*)."
                )

        # If it doesn't match a quick intent, fall back to Vector DB RAG for policy / FAQ Q&A
        return await cls._execute_rag_flow(db, member, message_text)

    @classmethod
    def _detect_static_intent(cls, text: str) -> Optional[str]:
        text = text.lower()
        if "savings" in text or "balance" in text or "my contributions" in text:
            return "SAVINGS_BALANCE"
        if "eligib" in text or "how much can i borrow" in text or "loan limit" in text or "qualif" in text:
            return "LOAN_ELIGIBILITY"
        if "my loan" in text or "loan status" in text or "outstanding loan" in text:
            return "LOAN_STATUS"
        if "device" in text or "lipa mdogo" in text or "phone status" in text or "imei" in text:
            return "DEVICE_STATUS"
        if "statement" in text or "get report" in text or "mini statement" in text:
            return "GENERATE_STATEMENT"
        return None

    @classmethod
    def _parse_loan_application_text(cls, text: str) -> Optional[Tuple[Decimal, int]]:
        """
        Parses text for loans: e.g. "Apply loan 5000 for 3 months" or "loan 10000 6 months"
        """
        import re
        text = text.lower()
        if "apply" in text or "loan" in text:
            # Look for number patterns: (amount) and (duration)
            # Find numbers
            numbers = re.findall(r'\d+', text)
            if len(numbers) >= 2:
                # Usually larger number is principal, smaller is months
                val1 = int(numbers[0])
                val2 = int(numbers[1])
                amount = Decimal(max(val1, val2))
                duration = min(val1, val2)
                if duration < 120: # Make sure duration represents months, not amount
                    return amount, duration
        return None

    @classmethod
    async def _execute_rag_flow(cls, db: AsyncSession, member: Member, question: str) -> str:
        """
        Executes RAG pipeline:
        1. Embeds question.
        2. Vector searches PostgreSQL.
        3. Generates LLM response based on retrieved facts.
        """
        # Generate question embedding
        try:
            query_embedding = await cls.get_embedding(question)
        except Exception:
            return "Sorry, I am having trouble connecting to my knowledge base right now. Please try again shortly."

        # Query similar documents
        # Cosine distance: <-> operator in Pgvector (represented as cosine_distance)
        docs_q = await db.execute(
            select(PolicyDocument)
            .order_by(PolicyDocument.embedding.cosine_distance(query_embedding))
            .limit(3)
        )
        matched_docs = docs_q.scalars().all()
        
        if not matched_docs:
            return "I didn't quite catch that. Could you please rephrase or ask about savings, loans, or device status?"
        
        context_chunks = []
        for d in matched_docs:
            context_chunks.append(f"Source: {d.title}\nContent: {d.content}")

        context = "\n\n---\n\n".join(context_chunks)

        system_prompt = (
            "You are Kiki, the friendly and supportive AI assistant for our Welfare SACCO.\n"
            "Your job is to answer member questions strictly using the provided SACCO policies and welfare rules context below.\n"
            "If the answer cannot be found in the context, politely state that you do not know the answer and suggest "
            "contacting the office support team.\n\n"
            "Context:\n"
            f"{context}\n\n"
            "Formatting Rules:\n"
            "- Keep answers clear, polite, and relatively short (under 4 sentences) as they are read on WhatsApp.\n"
            "- Use bold styling for key terms (e.g. *bold text* like WhatsApp formatting).\n"
            "- Avoid mentioning technical terms like 'context', 'RAG', or 'vector search'."
        )

        user_prompt = f"Member {member.full_name} asks: {question}"
        
        reply = await cls.generate_completion(system_prompt, user_prompt)
        
        # Log conversation to database
        chat_log = AIConversation(
            member_id=member.id,
            role="user",
            message_content=question,
            context_retrieved=context
        )
        db.add(chat_log)
        
        bot_log = AIConversation(
            member_id=member.id,
            role="assistant",
            message_content=reply
        )
        db.add(bot_log)
        await db.flush()

        return reply
