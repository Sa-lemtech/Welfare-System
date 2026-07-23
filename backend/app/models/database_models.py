import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Table, 
    Numeric, Integer, Text, Index
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
from pgvector.sqlalchemy import Vector

from app.core.database import Base

# Many-to-Many association table for Role and Permission
role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)
)

class Role(Base):
    __tablename__ = "roles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, index=True) # SUPER_ADMIN, TREASURER, CHAIRPERSON, LOANS_OFFICER, AUDITOR, SUPPORT, READ_ONLY
    description: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    permissions: Mapped[List["Permission"]] = relationship(
        secondary=role_permissions, back_populates="roles", lazy="selectin"
    )
    users: Mapped[List["User"]] = relationship(back_populates="role")

class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(100), unique=True, index=True) # e.g. "loan:approve", "ledger:post", "payment:reverse"
    description: Mapped[Optional[str]] = mapped_column(String(255))

    # Relationships
    roles: Mapped[List[Role]] = relationship(secondary=role_permissions, back_populates="permissions")

class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"))
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    role: Mapped[Role] = relationship(back_populates="users", lazy="selectin")
    audit_logs: Mapped[List["AuditLog"]] = relationship(back_populates="user")

class Member(Base):
    __tablename__ = "members"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True) # Optional back-office linkage
    member_id: Mapped[Optional[str]] = mapped_column(String(50), unique=True, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, index=True) # WhatsApp number (e.g. +254712345678)
    status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, APPROVED, REJECTED, SUSPENDED
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    kyc: Mapped[Optional["MemberKYC"]] = relationship(back_populates="member", uselist=False, cascade="all, delete-orphan")
    loans: Mapped[List["Loan"]] = relationship(back_populates="member")
    device_installments: Mapped[List["DeviceInstallment"]] = relationship(back_populates="member")
    ai_conversations: Mapped[List["AIConversation"]] = relationship(back_populates="member")

class MemberKYC(Base):
    __tablename__ = "member_kyc"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), unique=True)
    national_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    document_url: Mapped[Optional[str]] = mapped_column(String(500))
    verification_status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, APPROVED, REJECTED
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    member: Mapped[Member] = relationship(back_populates="kyc")

class Account(Base):
    """
    Chart of Accounts for general double entry ledger.
    """
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True) # e.g. "1000", "1100", "2000"
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(50)) # ASSET, LIABILITY, EQUITY, REVENUE, EXPENSE
    description: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    ledger_lines: Mapped[List["GeneralLedger"]] = relationship(back_populates="account")

class JournalEntry(Base):
    """
    Header for a set of double-entry rows. debits == credits.
    """
    __tablename__ = "journal_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("members.id", ondelete="SET NULL"), nullable=True, index=True)
    entry_date: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    description: Mapped[str] = mapped_column(String(255))
    reference_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True) # e.g., loan_id, payment_id, mpesa_txn_id
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True) # e.g., LOAN_DISBURSEMENT, LOAN_REPAYMENT, MPESA_DEPOSIT
    posted_by: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    lines: Mapped[List["GeneralLedger"]] = relationship(
        back_populates="journal_entry", cascade="all, delete-orphan", lazy="selectin"
    )
    member: Mapped[Optional[Member]] = relationship()

class GeneralLedger(Base):
    """
    Double-entry line item. Debit or Credit.
    """
    __tablename__ = "general_ledger"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    journal_entry_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("journal_entries.id", ondelete="CASCADE"))
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("accounts.id"))
    debit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    credit: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    journal_entry: Mapped[JournalEntry] = relationship(back_populates="lines")
    account: Mapped[Account] = relationship(back_populates="ledger_lines")

class Loan(Base):
    __tablename__ = "loans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("members.id", ondelete="RESTRICT"))
    principal_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    interest_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4)) # monthly rate e.g. 0.0100 (1%)
    duration_months: Mapped[int] = mapped_column(Integer)
    outstanding_principal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    outstanding_interest: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, APPROVED, REJECTED, DISBURSED, ACTIVE, FULLY_PAID, OVERDUE
    applied_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    approved_by: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    due_date: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    
    # AI and risk attributes
    risk_score: Mapped[str] = mapped_column(String(20), default="MEDIUM") # LOW, MEDIUM, HIGH
    risk_explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    prequalification_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True) # Qualified, Not Qualified
    
    restructured: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    member: Mapped[Member] = relationship(back_populates="loans")
    repayments: Mapped[List["LoanRepayment"]] = relationship(back_populates="loan")

class LoanRepayment(Base):
    __tablename__ = "loan_repayments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    loan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("loans.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    principal_portion: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    interest_portion: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    penalty_portion: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    repayment_date: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    transaction_reference: Mapped[str] = mapped_column(String(100), index=True) # Links to Mpesa or JournalEntry ref
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    loan: Mapped[Loan] = relationship(back_populates="repayments")

class DeviceInstallment(Base):
    """
    Lipa Mdogo Mdogo device financing tracker.
    """
    __tablename__ = "device_installments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("members.id", ondelete="RESTRICT"))
    device_type: Mapped[str] = mapped_column(String(100))
    imei: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    monthly_installment: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    outstanding_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    arrears: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    payment_status: Mapped[str] = mapped_column(String(50), default="ACTIVE") # ACTIVE, PAID, OVERDUE
    lock_status: Mapped[str] = mapped_column(String(50), default="UNLOCKED") # LOCKED, UNLOCKED
    last_payment_date: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    member: Mapped[Member] = relationship(back_populates="device_installments")

class MpesaTransaction(Base):
    __tablename__ = "mpesa_transactions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("members.id", ondelete="SET NULL"), nullable=True)
    reference_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    reference_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True) # SAVINGS, LOAN_REPAYMENT, DEVICE_PAYMENT
    merchant_request_id: Mapped[str] = mapped_column(String(100), index=True)
    checkout_request_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    transaction_type: Mapped[str] = mapped_column(String(50)) # STK_PUSH, C2B, B2C
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    phone_number: Mapped[str] = mapped_column(String(20))
    mpesa_receipt_number: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    result_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    result_desc: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, COMPLETED, FAILED
    raw_callback_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    member: Mapped[Optional[Member]] = relationship()

class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    recipient: Mapped[str] = mapped_column(String(100)) # Phone or Email
    channel: Mapped[str] = mapped_column(String(50)) # WHATSAPP, SMS, EMAIL
    template_name: Mapped[str] = mapped_column(String(100))
    template_payload: Mapped[str] = mapped_column(Text) # JSON string
    status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, SENT, FAILED
    error_message: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    member_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("members.id", ondelete="SET NULL"), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(default=datetime.utcnow, index=True)
    action: Mapped[str] = mapped_column(String(100), index=True) # e.g. "LOAN_APPROVE", "PAYMENT_REVERSAL"
    previous_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    device_info: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    user: Mapped[Optional[User]] = relationship(back_populates="audit_logs")

class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20)) # user, assistant
    message_content: Mapped[str] = mapped_column(Text)
    context_retrieved: Mapped[Optional[str]] = mapped_column(Text, nullable=True) # RAG context
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    member: Mapped[Member] = relationship(back_populates="ai_conversations")

class PolicyDocument(Base):
    """
    RAG knowledge base items with embedding vectors.
    """
    __tablename__ = "policy_documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    # pgvector Vector Type
    embedding = Column(Vector(1536)) # Match dimensions of OpenAI (1536) or Gemini (768) embeddings. Will default to 1536.
    chunk_index: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    value: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

class ChatbotLog(Base):
    __tablename__ = "chatbot_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("members.id", ondelete="SET NULL"), nullable=True)
    incoming_message: Mapped[str] = mapped_column(Text)
    raw_llm_response: Mapped[str] = mapped_column(Text)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.0000"))
    is_unrecognized: Mapped[bool] = mapped_column(default=False)
    mapped_intent: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    member: Mapped[Optional[Member]] = relationship()

class MpesaCallback(Base):
    __tablename__ = "mpesa_callbacks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    checkout_request_id: Mapped[str] = mapped_column(String(100), index=True)
    merchant_request_id: Mapped[str] = mapped_column(String(100))
    member_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("members.id", ondelete="SET NULL"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    status: Mapped[str] = mapped_column(String(50), default="PENDING") # PENDING, SUCCESS, FAILED, TIMEOUT
    safaricom_error_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    member: Mapped[Optional[Member]] = relationship()

class DeviceLease(Base):
    __tablename__ = "device_leases"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    member_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("members.id", ondelete="RESTRICT"))
    device_imei: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    device_type: Mapped[str] = mapped_column(String(100))
    total_device_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    weekly_installment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0.00"))
    lock_state: Mapped[str] = mapped_column(String(50), default="ACTIVE") # ACTIVE, WARNING, LOCKED
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    member: Mapped[Member] = relationship()

class AuditTrail(Base):
    __tablename__ = "audit_trails"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    admin_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    action_executed: Mapped[str] = mapped_column(String(100)) # e.g. MANUAL_LOAN_OVERRIDE
    target_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    timestamp: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    details: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    admin_user: Mapped[User] = relationship()
