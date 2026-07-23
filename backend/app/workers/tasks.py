import asyncio
import logging
from uuid import UUID
from celery import shared_task

from app.core.database import async_session_factory
from app.services.statement_engine import StatementEngine
from app.services.whatsapp_service import WhatsappService
from app.services.device_service import DeviceService
from app.models.database_models import Member, GeneralLedger
from sqlalchemy import select, func

logger = logging.getLogger(__name__)

def run_async(coro):
    """
    Helper to run async coroutines in Celery's synchronous worker threads.
    """
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)

@shared_task
def generate_and_send_statement_task(member_id_str: str) -> str:
    """
    Background job that generates a member's PDF financial statement
    and dispatches it via WhatsApp media message.
    """
    member_id = UUID(member_id_str)
    
    async def _execute():
        async with async_session_factory() as db:
            member_q = await db.execute(select(Member).filter(Member.id == member_id))
            member = member_q.scalars().first()
            if not member:
                logger.error(f"Member {member_id} not found in background statement task.")
                return False

            logger.info(f"Generating statement PDF for member: {member.full_name}")
            pdf_path = await StatementEngine.generate_member_statement(db, member_id)
            
            # In a real deployed app, you would upload the PDF to Cloud Storage (AWS S3, GCP GCS)
            # to generate a public download URL. For local/development, we mock the serving URL:
            filename = os.path.basename(pdf_path)
            public_url = f"https://welfare-sacco-api.com/static/statements/{filename}"
            
            # Send file via WhatsApp Cloud API
            await WhatsappService.send_pdf_document(
                recipient_phone=member.phone_number,
                pdf_url=public_url,
                filename=filename,
                caption=f"Hello {member.full_name}, here is your requested Welfare Sacco Financial Statement."
            )
            return True

    try:
        import os
        success = run_async(_execute())
        return "SUCCESS" if success else "FAILED"
    except Exception as e:
        logger.error(f"Error running generate_and_send_statement_task: {e}")
        return f"ERROR: {str(e)}"

@shared_task(name="app.workers.tasks.evaluate_device_loans_task")
def evaluate_device_loans_task() -> str:
    """
    Periodic job that verifies Lipa Mdogo Mdogo installments arrears
    and sends lock commands to devices violating policy rules.
    """
    async def _execute():
        async with async_session_factory() as db:
            logger.info("Executing periodic device lock evaluations...")
            await DeviceService.evaluate_device_locks(db)
            return True
            
    try:
        run_async(_execute())
        return "COMPLETED"
    except Exception as e:
        logger.error(f"Error running evaluate_device_loans_task: {e}")
        return f"ERROR: {str(e)}"

@shared_task(name="app.workers.tasks.reconcile_ledger_task")
def reconcile_ledger_task() -> str:
    """
    Periodic reconciliation auditing.
    Checks that overall Sum(Debits) == Sum(Credits) across the platform ledger.
    """
    async def _execute():
        async with async_session_factory() as db:
            logger.info("Running general ledger double-entry sanity audit...")
            q = await db.execute(
                select(
                    func.sum(GeneralLedger.debit).label("total_debits"),
                    func.sum(GeneralLedger.credit).label("total_credits")
                )
            )
            res = q.first()
            if not res:
                return "No ledger entries to audit."
                
            debits = res.total_debits or 0
            credits = res.total_credits or 0
            
            diff = debits - credits
            if diff != 0:
                logger.critical(f"LEDGER MISMATCH AUDIT FAILED! Diff: {diff}. Total Debits: {debits}, Total Credits: {credits}")
                return f"MISMATCH: Diff: {diff}"
                
            logger.info(f"Ledger reconciliation passed. Total Balance: KES {debits:,.2f}")
            return "PASSED"
            
    try:
        status = run_async(_execute())
        return status
    except Exception as e:
        logger.error(f"Error running reconcile_ledger_task: {e}")
        return f"ERROR: {str(e)}"

@shared_task
def send_whatsapp_text_task(recipient_phone: str, message: str) -> bool:
    """
    Background job to send direct WhatsApp messages.
    """
    async def _execute():
        return await WhatsappService.send_text_message(recipient_phone, message)
        
    try:
        return run_async(_execute())
    except Exception as e:
        logger.error(f"Failed in send_whatsapp_text_task: {e}")
        return False
