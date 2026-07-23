import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_factory
from app.services.ledger_engine import LedgerEngine

# Import Routers
from app.api.routes.auth import router as auth_router
from app.api.routes.members import router as members_router
from app.api.routes.loans import router as loans_router
from app.api.routes.mpesa import router as mpesa_router
from app.api.routes.whatsapp import router as whatsapp_router
from app.api.routes.chatbot_logs import router as chatbot_logs_router
from app.api.routes.transactions import router as transactions_router
from app.api.routes.device_leases import router as device_leases_router
from app.api.routes.audit_trails import router as audit_trails_router
from app.services.whatsapp_agent.router import router as whatsapp_agent_router

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Scalable enterprise double-entry SACCO system with WhatsApp AI Agent integration.",
    version="1.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json"
)

# Set CORS origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"https?://.*", # Allow other origins dynamically while supporting credentials
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static folder for ReportLab statements
STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(os.path.join(STATIC_DIR, "statements"), exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Register API Routers
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(members_router, prefix=settings.API_V1_STR)
app.include_router(loans_router, prefix=settings.API_V1_STR)
app.include_router(mpesa_router, prefix=settings.API_V1_STR)
app.include_router(whatsapp_router, prefix=settings.API_V1_STR)
app.include_router(chatbot_logs_router, prefix=settings.API_V1_STR)
app.include_router(transactions_router, prefix=settings.API_V1_STR)
app.include_router(device_leases_router, prefix=settings.API_V1_STR)
app.include_router(audit_trails_router, prefix=settings.API_V1_STR)
app.include_router(whatsapp_agent_router)

# M-Pesa direct callback route to handle webhook URLs ending in /api/v1/mpesa-callback
from fastapi import Request
from app.services.mpesa_service import MpesaService
from app.core.database import get_db

@app.post("/api/v1/mpesa-callback")
async def mpesa_callback_direct(request: Request, db: AsyncSession = Depends(get_db)):
    import logging
    logger = logging.getLogger(__name__)
    # print("DEBUG: Callback received! Payload:", await request.json(), flush=True)
    logger.info(f"DEBUG: Callback received! Payload: {await request.json()}")
    try:
        payload = await request.json()
        await MpesaService.process_callback(db, payload)
        # print("DEBUG: Database operation completed successfully.", flush=True)
        logger.info("DEBUG: Database operation completed successfully.")
        return {"ResultCode": 0, "ResultDesc": "Success"}
    except Exception as e:
        # print(f"CRITICAL ERROR: The database save failed because: {str(e)}", flush=True)
        logger.error(f"CRITICAL ERROR: The database save failed because: {str(e)}")
        import traceback
        traceback.print_exc()
        return {"ResultCode": 1, "ResultDesc": "Internal Callback Handling Error"}


@app.on_event("startup")
async def startup_event():
    """
    On startup, bootstrap standard Sacco Accounts and log token verification details.
    """
    token = settings.WHATSAPP_TOKEN
    token_len = len(token) if token else 0
    token_preview = f"{token[:6]}...{token[-4:]}" if token_len > 10 else ("EMPTY" if token_len == 0 else "*****")
    print(f"\n========================================", flush=True)
    print(f"[WHATSAPP TOKEN VERIFICATION ON STARTUP]", flush=True)
    print(f"Token Length: {token_len}", flush=True)
    print(f"Masked Token: {token_preview}", flush=True)
    print(f"Phone Number ID: '{settings.WHATSAPP_PHONE_NUMBER_ID}'", flush=True)
    print(f"========================================\n", flush=True)

    async with async_session_factory() as db:
        try:
            await LedgerEngine.initialize_chart_of_accounts(db)
            print("Successfully bootstrapped general ledger Chart of Accounts.")
        except Exception as e:
            print(f"Error seeding ledger accounts on startup: {e}")

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": settings.PROJECT_NAME,
        "docs": "/docs"
    }
