from pydantic import BaseModel, EmailStr, Field, field_validator
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

# ==========================================
# AUTHENTICATION & USERS
# ==========================================

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: Optional[UUID] = None
    role: Optional[str] = None
    permissions: List[str] = []

class UserLogin(BaseModel):
    username: str
    password: str

class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: str
    role_id: UUID

class RoleResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True

class PermissionResponse(BaseModel):
    id: UUID
    code: str
    description: Optional[str]
    
    class Config:
        from_attributes = True

class UserResponse(BaseModel):
    id: UUID
    username: str
    email: EmailStr
    full_name: str
    role: RoleResponse
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# MEMBERS & KYC
# ==========================================

class MemberKYCBase(BaseModel):
    national_id: str
    address: Optional[str] = None
    document_url: Optional[str] = None

class MemberKYCCreate(MemberKYCBase):
    member_id: UUID

class MemberKYCResponse(MemberKYCBase):
    id: UUID
    verification_status: str
    verified_by: Optional[UUID] = None
    verified_at: Optional[datetime] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

class MemberCreate(BaseModel):
    full_name: str
    phone_number: str # e.g. "+254712345678"
    national_id: str
    address: Optional[str] = None
    document_url: Optional[str] = None

class MemberUpdate(BaseModel):
    full_name: Optional[str] = None
    phone_number: Optional[str] = None
    status: Optional[str] = None # PENDING, APPROVED, REJECTED, SUSPENDED

class MemberResponse(BaseModel):
    id: UUID
    user_id: Optional[UUID] = None
    member_id: Optional[str] = None
    full_name: str
    phone_number: str
    status: str
    kyc: Optional[MemberKYCResponse] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# CHART OF ACCOUNTS & DOUBLE-ENTRY LEDGER
# ==========================================

class AccountCreate(BaseModel):
    code: str
    name: str
    type: str # ASSET, LIABILITY, EQUITY, REVENUE, EXPENSE
    description: Optional[str] = None

class AccountResponse(AccountCreate):
    id: UUID
    created_at: datetime
    
    class Config:
        from_attributes = True

class LedgerLineCreate(BaseModel):
    account_id: UUID
    debit: Decimal = Field(default=Decimal("0.00"), ge=0)
    credit: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator('debit', 'credit')
    @classmethod
    def round_decimal(cls, v: Decimal) -> Decimal:
        return round(v, 2)

class JournalEntryCreate(BaseModel):
    member_id: Optional[UUID] = None
    description: str
    reference_id: Optional[UUID] = None
    reference_type: Optional[str] = None # e.g. LOAN_DISBURSEMENT, MPESA_DEPOSIT
    lines: List[LedgerLineCreate]

    @field_validator('lines')
    @classmethod
    def validate_double_entry(cls, lines: List[LedgerLineCreate]) -> List[LedgerLineCreate]:
        total_debit = sum(line.debit for line in lines)
        total_credit = sum(line.credit for line in lines)
        if total_debit != total_credit:
            raise ValueError(f"Debits ({total_debit}) and Credits ({total_credit}) must balance.")
        if total_debit <= 0:
            raise ValueError("Transaction amount must be greater than zero.")
        return lines

class LedgerLineResponse(BaseModel):
    id: UUID
    account_id: UUID
    account: AccountResponse
    debit: Decimal
    credit: Decimal
    created_at: datetime
    
    class Config:
        from_attributes = True

class JournalEntryResponse(BaseModel):
    id: UUID
    member_id: Optional[UUID]
    entry_date: datetime
    description: str
    reference_id: Optional[UUID]
    reference_type: Optional[str]
    posted_by: Optional[UUID]
    lines: List[LedgerLineResponse]
    created_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# LOAN SYSTEM
# ==========================================

class LoanCreate(BaseModel):
    member_id: UUID
    principal_amount: Decimal = Field(gt=0)
    duration_months: int = Field(gt=0)

class LoanApproval(BaseModel):
    status: str # APPROVED or REJECTED
    risk_score: Optional[str] = None
    risk_explanation: Optional[str] = None

class LoanRepaymentCreate(BaseModel):
    loan_id: UUID
    amount: Decimal = Field(gt=0)
    transaction_reference: str

class LoanRepaymentResponse(BaseModel):
    id: UUID
    loan_id: UUID
    amount: Decimal
    principal_portion: Decimal
    interest_portion: Decimal
    penalty_portion: Decimal
    repayment_date: datetime
    transaction_reference: str
    
    class Config:
        from_attributes = True

class LoanResponse(BaseModel):
    id: UUID
    member_id: UUID
    member: Optional[MemberResponse] = None
    principal_amount: Decimal
    interest_rate: Decimal
    duration_months: int
    outstanding_principal: Decimal
    outstanding_interest: Decimal
    status: str
    risk_score: str
    risk_explanation: Optional[str]
    prequalification_status: Optional[str] = None
    restructured: bool
    due_date: Optional[datetime]
    applied_at: datetime
    approved_by: Optional[UUID]
    approved_at: Optional[datetime]
    created_at: datetime
    repayments: List[LoanRepaymentResponse] = []
    
    class Config:
        from_attributes = True

# ==========================================
# DEVICE FINANCING
# ==========================================

class DeviceInstallmentCreate(BaseModel):
    member_id: UUID
    device_type: str
    imei: str
    total_cost: Decimal = Field(gt=0)
    monthly_installment: Decimal = Field(gt=0)

class DeviceInstallmentResponse(DeviceInstallmentCreate):
    id: UUID
    paid_amount: Decimal
    outstanding_balance: Decimal
    arrears: Decimal
    payment_status: str
    lock_status: str
    last_payment_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# MPESA TRANSACTIONS
# ==========================================

class MpesaStkPushRequest(BaseModel):
    member_id: UUID
    amount: Decimal = Field(gt=0)
    phone_number: str # e.g. "254712345678"

class MpesaTransactionResponse(BaseModel):
    id: UUID
    member_id: Optional[UUID]
    reference_id: Optional[UUID]
    reference_type: Optional[str]
    merchant_request_id: str
    checkout_request_id: str
    transaction_type: str
    amount: Decimal
    phone_number: str
    mpesa_receipt_number: Optional[str]
    status: str
    result_code: Optional[int]
    result_desc: Optional[str]
    created_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# AI AND CHATBOT
# ==========================================

class ChatRequest(BaseModel):
    phone_number: str
    message: str

class ChatResponse(BaseModel):
    reply: str
    requires_escalation: bool = False

# ==========================================
# AUDIT LOGS
# ==========================================

class AuditLogResponse(BaseModel):
    id: UUID
    user_id: Optional[UUID]
    member_id: Optional[UUID]
    timestamp: datetime
    action: str
    previous_value: Optional[str]
    new_value: Optional[str]
    source_ip: Optional[str]
    device_info: Optional[str]
    
    class Config:
        from_attributes = True

# ==========================================
# SYSTEM SETTINGS
# ==========================================

class SystemSettingUpdate(BaseModel):
    value: str
    description: Optional[str] = None

class SystemSettingResponse(BaseModel):
    id: UUID
    key: str
    value: str
    description: Optional[str]
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ==========================================
# SMART WELFARE MANAGER EXTENSIONS
# ==========================================

class ChatbotLogResponse(BaseModel):
    id: UUID
    member_id: Optional[UUID]
    incoming_message: str
    raw_llm_response: str
    confidence_score: Decimal
    is_unrecognized: bool
    mapped_intent: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class ChatbotLogUpdate(BaseModel):
    mapped_intent: str

class ChatbotSimulateRequest(BaseModel):
    phone: str
    message: str

class MpesaCallbackResponse(BaseModel):
    id: UUID
    checkout_request_id: str
    merchant_request_id: str
    member_id: Optional[UUID]
    amount: Decimal
    status: str
    safaricom_error_code: Optional[str]
    error_description: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class DeviceLeaseResponse(BaseModel):
    id: UUID
    member_id: UUID
    device_imei: str
    device_type: str
    total_device_cost: Decimal
    weekly_installment_amount: Decimal
    amount_paid: Decimal
    lock_state: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class DeviceLeaseUpdate(BaseModel):
    lock_state: str

class AuditTrailResponse(BaseModel):
    id: UUID
    admin_user_id: UUID
    action_executed: str
    target_record_id: Optional[UUID]
    timestamp: datetime
    details: Optional[str]

    class Config:
        from_attributes = True

class LoanDisbursalRequest(BaseModel):
    super_admin_override: bool = False
    override_memo: Optional[str] = None
