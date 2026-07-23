import uuid
import logging
import re
from datetime import datetime
from typing import Optional, List, Dict, Any
import pytz
import anyio
import google.generativeai as genai
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.database_models import Member, PolicyDocument, AIConversation, ChatbotLog, User, Role
from app.services.whatsapp_agent.security_rbac import (
    SecurityRBACInterceptor,
    SecurityContext,
    RoleEnum,
    ToolCategory
)
from app.services.whatsapp_agent.session_manager import SessionManager
from app.services.whatsapp_agent.tool_registry import ToolRegistry
from app.services.whatsapp_agent.tools import (
    get_member_profile,
    search_members,
    get_member_balance,
    get_contribution_history,
    get_member_loans,
    get_loan_details,
    get_loan_eligibility,
    calculate_loan_repayment,
    simulate_loan,
    get_overdue_loans,
    get_members_in_arrears,
    get_financial_ratios,
    generate_member_statement,
    get_dashboard_metrics,
    financial_summary,
    compare_periods,
    get_high_risk_loans
)

logger = logging.getLogger(__name__)

# Configure the Generative AI SDK if API key is provided
if getattr(settings, "GEMINI_API_KEY", None):
    genai.configure(api_key=settings.GEMINI_API_KEY)

class KikiAgent:
    """
    Kiki Financial Copilot implementing Dual-Brain Architecture:
    - Brain 1: Structured DB & Backend Financial Service Tool Dispatcher (Zero Direct SQL).
    - Brain 2: ChromaDB / PgVector RAG Policy Document Engine.
    """

    @classmethod
    async def authenticate_user(cls, db: AsyncSession, phone_number: str) -> Optional[Member]:
        """
        Check if the phone number exists in 'members' database, supporting multiple format variations.
        """
        phone = phone_number.strip()
        if phone.startswith("whatsapp:"):
            phone = phone.replace("whatsapp:", "")
        
        clean_phone = phone.replace("+", "").replace(" ", "").strip()
        possible_formats = [
            phone,
            clean_phone,
            f"+{clean_phone}"
        ]
        if clean_phone.startswith("254"):
            possible_formats.append("0" + clean_phone[3:])
        elif clean_phone.startswith("0"):
            possible_formats.append("254" + clean_phone[1:])
            possible_formats.append("+254" + clean_phone[1:])
        
        stmt = select(Member).where(Member.phone_number.in_(possible_formats))
        result = await db.execute(stmt)
        member = result.scalars().first()
        return member

    @classmethod
    async def get_user_role(cls, db: AsyncSession, member: Member) -> RoleEnum:
        """
        Resolves member's RBAC role from linked User account or defaults to MEMBER.
        """
        if member.user_id:
            user_q = await db.execute(select(User).where(User.id == member.user_id))
            user = user_q.scalars().first()
            if user and user.role:
                r_name = user.role.name.upper()
                if "ADMIN" in r_name:
                    return RoleEnum.ADMINISTRATOR
                elif "TREASURER" in r_name or "CHAIR" in r_name:
                    return RoleEnum.TREASURER
        return RoleEnum.MEMBER

    @classmethod
    def format_time(cls, utc_timestamp: datetime) -> Optional[datetime]:
        """
        Convert UTC timestamps to 'Africa/Nairobi' time.
        """
        if not utc_timestamp:
            return None
        if utc_timestamp.tzinfo is None:
            utc_timestamp = pytz.utc.localize(utc_timestamp)
        nairobi_tz = pytz.timezone("Africa/Nairobi")
        return utc_timestamp.astimezone(nairobi_tz)

    @classmethod
    async def get_embedding(cls, text: str) -> List[float]:
        """
        Generates text embedding vector using Google Gemini Embeddings API.
        """
        if not getattr(settings, "GEMINI_API_KEY", None):
            return [0.01] * getattr(settings, "VECTOR_DB_DIMENSION", 1536)

        def embed():
            response = genai.embed_content(
                model="models/text-embedding-004",
                content=text,
                output_dimensionality=getattr(settings, "VECTOR_DB_DIMENSION", 1536)
            )
            emb = response.get("embedding", []) if isinstance(response, dict) else getattr(response, "embedding", [])
            if isinstance(emb, list) and len(emb) > 0 and isinstance(emb[0], list):
                return emb[0]
            return emb

        try:
            return await anyio.to_thread.run_sync(embed)
        except Exception as e:
            logger.error(f"Gemini embedding generation failed: {e}")
            return [0.01] * getattr(settings, "VECTOR_DB_DIMENSION", 1536)

    @classmethod
    async def get_gemini_response(cls, system_prompt: str, user_prompt: str) -> str:
        """
        Integrates with Gemini for generating human-like responses.
        """
        if not getattr(settings, "GEMINI_API_KEY", None):
            return "Kiki AI is currently in offline/mock mode. Please contact the administrator to set API keys."

        try:
            model = genai.GenerativeModel(
                model_name="gemini-3.5-flash",
                system_instruction=system_prompt
            )
            
            def generate():
                response = model.generate_content(
                    user_prompt,
                    generation_config=genai.types.GenerationConfig(temperature=0.7)
                )
                return response.text

            reply = await anyio.to_thread.run_sync(generate)
            return reply
        except Exception as e:
            logger.error(f"Gemini completion failed: {e}")
            return "I encountered a technical issue while generating your response via Gemini. Please try again shortly."

    @classmethod
    def is_swahili_text(cls, text: str) -> bool:
        """
        Detects if input text is Swahili.
        """
        text = text.lower().strip()
        swahili_words = [
            "na", "kwa", "ya", "ni", "habari", "sana", "jambo", "mambo", "ongea", "msimamizi",
            "salio", "akiba", "michango", "malipo", "historia", "taarifa", "mkopo", "mikopo",
            "vipi", "shwari", "salamu", "asante", "hujambo", "sijambo", "habari gani", "lalamiko",
            "huduma", "tafadhali", "angalia", "wasiliana", "kopa"
        ]
        for word in swahili_words:
            if re.search(rf"\b{word}\b", text):
                return True
        return False

    @classmethod
    def is_financial_or_transactional_query(cls, message: str) -> bool:
        """
        Intent Classifier routing to Brain 1 (Structured DB Tools) vs Brain 2 (RAG Policies).
        """
        msg_lower = message.lower().strip()
        financial_keywords = [
            "balance", "savings", "saving", "deposit", "deposits", "contribution", "contributions",
            "payment", "payments", "statement", "statements", "debit", "credit",
            "loan", "loans", "borrow", "borrowing", "lending", "eligibility", "repayment", "repay",
            "summary", "compare", "performance", "overdue", "arrears", "ratio", "ratios",
            "dashboard", "kpis", "salio", "akiba", "michango", "malipo", "historia", "taarifa",
            "mkopo", "mikopo", "kopa", "usawa"
        ]
        return any(re.search(rf"\b{kw}\b", msg_lower) for kw in financial_keywords)

    @classmethod
    def get_core_rules_prompt(cls, project_name: str) -> str:
        return f"""Kiki's Identity & Core Behavioral Rules:
1. Role & Identity: You are Kiki, the official AI financial assistant for the {project_name}.
2. Zero Direct SQL: You operate strictly by reasoning over structured service data provided to you.
3. Accuracy & Privacy: Only provide information derived from authenticated member data or Sacco policies. Never share another member's account info.
4. Language: Respond in the exact language used by the user (English or Swahili).
5. Tone & Formatting: Professional, concise, WhatsApp bulleted markdown (*bold*, lists).
"""

    @classmethod
    async def execute_brain_1_flow(
        cls,
        db: AsyncSession,
        member: Member,
        role: RoleEnum,
        message: str
    ) -> str:
        """
        BRAIN 1 EXECUTION: Structured DB Service Tools (Zero Direct SQL).
        Invokes RBAC Interceptor, executes Python service modules, logs audit entries,
        and synthesizes natural language response.
        """
        is_swa = cls.is_swahili_text(message)
        context = SecurityContext(
            user_id=member.user_id,
            member_id=member.id,
            phone_number=member.phone_number,
            role=role
        )

        msg_lower = message.lower().strip()
        t_start = datetime.utcnow()

        # 1. Dispatch appropriate service tool based on intent & parameters
        tool_name = "getMemberBalance"
        category = ToolCategory.MEMBER_SERVICE
        raw_result: Any = {}

        if "statement" in msg_lower or "taarifa" in msg_lower:
            tool_name = "generateMemberStatement"
            category = ToolCategory.REPORTING_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"member_id": str(member.id)})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await generate_member_statement(db, user_id=uuid.UUID(params["member_id"]))

        elif "eligibil" in msg_lower or "kopa" in msg_lower or "eligible" in msg_lower:
            tool_name = "getLoanEligibility"
            category = ToolCategory.LOAN_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"member_id": str(member.id)})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await get_loan_eligibility(db, user_id=uuid.UUID(params["member_id"]))

        elif "compare" in msg_lower or "linganisha" in msg_lower:
            tool_name = "comparePeriods"
            category = ToolCategory.COMPARISON_SERVICE
            curr_p = {"start_date": "2026-07-01", "end_date": "2026-07-31"}
            prev_p = {"start_date": "2026-06-01", "end_date": "2026-06-30"}
            params = SecurityRBACInterceptor.sanitize_and_scope_params(
                context, tool_name, {"metric": "contributions", "current_period": curr_p, "previous_period": prev_p}
            )
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await compare_periods(db, metric="contributions", current_period=curr_p, previous_period=prev_p)

        elif "summary" in msg_lower or "muhtasari" in msg_lower:
            tool_name = "financialSummary"
            category = ToolCategory.ANALYTICS_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"metric": "contributions"})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await financial_summary(db, metric="contributions")

        elif "overdue" in msg_lower or "defaulter" in msg_lower:
            tool_name = "getOverdueLoans"
            category = ToolCategory.LOAN_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await get_overdue_loans(db)

        elif "risk" in msg_lower:
            tool_name = "getHighRiskLoans"
            category = ToolCategory.RISK_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await get_high_risk_loans(db)

        elif "loan" in msg_lower or "mkopo" in msg_lower or "mikopo" in msg_lower:
            tool_name = "getMemberLoans"
            category = ToolCategory.LOAN_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"member_id": str(member.id)})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await get_member_loans(db, user_id=uuid.UUID(params["member_id"]))

        elif "history" in msg_lower or "michango" in msg_lower or "contribution" in msg_lower:
            tool_name = "getContributionHistory"
            category = ToolCategory.MEMBER_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"member_id": str(member.id)})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                raw_result = await get_contribution_history(db, user_id=uuid.UUID(params["member_id"]), limit=5)

        else:
            # Default to getMemberBalance
            tool_name = "getMemberBalance"
            category = ToolCategory.MEMBER_SERVICE
            params = SecurityRBACInterceptor.sanitize_and_scope_params(context, tool_name, {"member_id": str(member.id)})
            if SecurityRBACInterceptor.is_authorized(context, tool_name, category):
                bal = await get_member_balance(db, user_id=uuid.UUID(params["member_id"]))
                raw_result = {"savings_balance": float(bal)}

        t_end = datetime.utcnow()
        duration_ms = int((t_end - t_start).total_seconds() * 1000)

        # 2. Write Immutable Audit Trail
        await SecurityRBACInterceptor.log_audit_trail(
            db, context, intent="BRAIN_1_DISPATCH", tool_name=tool_name, params={"query": message}, execution_time_ms=duration_ms
        )

        # 3. Synthesize Natural Language Response using Gemini
        balance = await get_member_balance(db, member.id)
        system_prompt = f"""{cls.get_core_rules_prompt(getattr(settings, "PROJECT_NAME", "Welfare Sacco"))}

You are Brain 1 (Structured DB Copilot) communicating with {member.full_name}.
Verified Member Balance: KES {balance:,.2f}

Executed Backend Tool: {tool_name}
Structured Tool Result (JSON):
{raw_result}

Instructions:
- Synthesize the JSON tool result into a warm, professional, WhatsApp-friendly response.
- Use bold text (*bold*) and bullet points for amounts.
- Respond in {"Swahili" if is_swa else "English"}.
"""
        return await cls.get_gemini_response(system_prompt, f"User asked: {message}")

    @classmethod
    async def execute_rag_flow(cls, db: AsyncSession, member: Member, question: str) -> str:
        """
        BRAIN 2 EXECUTION: Policy Document ChromaDB / PgVector RAG Engine.
        """
        is_swa = cls.is_swahili_text(question)

        try:
            query_embedding = await cls.get_embedding(question)
        except Exception as e:
            logger.error(f"RAG embedding lookup failure: {e}")
            if is_swa:
                return "Samahani, ninapata shida kuunganisha kwenye hifadhi ya maarifa sasa hivi."
            return "Sorry, I am having trouble connecting to my knowledge base right now."

        try:
            docs_q = await db.execute(
                select(PolicyDocument)
                .order_by(PolicyDocument.embedding.cosine_distance(query_embedding))
                .limit(3)
            )
            matched_docs = docs_q.scalars().all()
        except Exception as e:
            logger.error(f"Pgvector query failed: {e}")
            matched_docs = []

        if not matched_docs:
            if is_swa:
                return "Samahani, sikuweza kupata taarifa hizo. Tafadhali angalia maelezo ya akaunti yako au wasiliana na msimamizi."
            return "I'm sorry, I couldn't retrieve that information. Please check your account details or contact the admin."

        context_chunks = [f"Source Document: {d.title}\nContent Chunk: {d.content}" for d in matched_docs]
        context = "\n\n---\n\n".join(context_chunks)

        system_prompt = (
            f"{cls.get_core_rules_prompt(getattr(settings, 'PROJECT_NAME', 'Welfare Sacco'))}\n\n"
            "You are Brain 2 (Policy RAG Engine) answering Sacco policy questions using the context below.\n"
            "Context:\n"
            f"{context}\n"
        )

        user_prompt = f"Member {member.full_name} asks: {question}"
        reply = await cls.get_gemini_response(system_prompt, user_prompt)
        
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

    @classmethod
    async def process_message(cls, db: AsyncSession, phone_number: str, message: str) -> str:
        """
        Processes incoming WhatsApp message via Dual-Brain Architecture:
        1. Authenticates user & checks application status.
        2. Checks explicit human escalation or dispute request.
        3. Checks DB mapped intent overrides (`ChatbotLog`).
        4. Routes to Brain 1 (Financial Services Tools) if query is transactional/financial.
        5. Routes to Brain 2 (ChromaDB / PgVector RAG) if query is policy/general FAQ.
        """
        is_swa = cls.is_swahili_text(message)

        # 1. Authenticate member
        member = await cls.authenticate_user(db, phone_number)
        if not member:
            if is_swa:
                return "Samahani, inaonekana bado wewe si mwanachama wa Welfare Sacco. Tafadhali wasiliana na msimamizi au ujisajili ili kupata huduma za Sacco."
            return "You are not yet a welfare member. Please contact the administrator or register to access Sacco services."

        if member.status != "APPROVED":
            if is_swa:
                return f"Karibu {member.full_name}. Hali ya ombi lako la uanachama kwa sasa ni: {member.status}."
            return f"Welcome {member.full_name}. Your membership application status is currently: {member.status}."

        # Security check: phone number isolation
        msg_lower = message.lower().strip()
        phone_matches = re.findall(r'(?:\+?254|0)[71]\d{8}', msg_lower)
        clean_user_phone = phone_number.replace("whatsapp:", "").strip()
        other_phones = [p for p in phone_matches if p not in clean_user_phone and p not in clean_user_phone.replace("+254", "0")]
        if other_phones:
            if is_swa:
                return "Siwezi kupata au kushiriki taarifa za akaunti za wanachama wengine."
            return "I cannot access or share information for other members' accounts."

        # Escalation check
        explicit_escalation = any(
            phrase in msg_lower
            for phrase in [
                "talk to human", "talk to admin", "human agent", "connect to human", "human administrator",
                "ongea na mtu", "wasiliana na msimamizi", "ongea na msimamizi", "transaction dispute", "wrong balance"
            ]
        )
        if explicit_escalation:
            if is_swa:
                return "Nimefikia kikomo cha usaidizi wangu wa kiotomatiki. Ninakuunganisha na msimamizi wa kibinadamu ambaye atakusaidia hivi karibuni."
            return "I've reached the limit of my automated assistance. I am connecting you with a human administrator who will help you shortly."

        # Check mapped intent overrides
        mapping_q = await db.execute(
            select(ChatbotLog)
            .filter(ChatbotLog.incoming_message.ilike(message.strip()))
            .filter(ChatbotLog.mapped_intent.isnot(None))
            .limit(1)
        )
        mapping = mapping_q.scalars().first()
        intent = mapping.mapped_intent if mapping else None

        if intent:
            if intent in ["INTENT_CHECK_SAVINGS", "SAVINGS_BALANCE"]:
                bal = await get_member_balance(db, member.id)
                if is_swa:
                    return f"Habari {member.full_name},\n\nSalio lako la sasa la Akiba/Michango ya Welfare ni *KES {bal:,.2f}*."
                return f"Hello {member.full_name},\n\nYour current Welfare Savings / Contributions balance is *KES {bal:,.2f}*."

        # DUAL-BRAIN INTENT ROUTING
        role = await cls.get_user_role(db, member)
        if cls.is_financial_or_transactional_query(message):
            # ROUTE TO BRAIN 1 (Structured DB & FastAPI Service Tools)
            return await cls.execute_brain_1_flow(db, member, role, message)
        else:
            # ROUTE TO BRAIN 2 (ChromaDB / PgVector Policy RAG)
            return await cls.execute_rag_flow(db, member, message)
