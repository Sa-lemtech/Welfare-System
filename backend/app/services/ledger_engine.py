from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.models.database_models import Account, JournalEntry, GeneralLedger
from app.schemas.schemas import JournalEntryCreate, LedgerLineCreate

class LedgerEngine:
    # Account Codes
    CASH_ACCOUNT = "1000"              # Asset: Cash/M-Pesa bank holdings
    LOAN_RECEIVABLE_ACCOUNT = "1100"   # Asset: Outstanding Loans principal
    DEVICE_RECEIVABLE_ACCOUNT = "1200" # Asset: Lipa Mdogo Mdogo device balances
    MEMBER_SAVINGS_ACCOUNT = "2000"    # Liability: Member Savings & Contributions
    SHARE_CAPITAL_ACCOUNT = "3000"     # Equity: Sacco member share capital
    INTEREST_INCOME_ACCOUNT = "4000"   # Revenue: Interest earned on loans
    PENALTY_INCOME_ACCOUNT = "4100"    # Revenue: Penalties collected on late repayments
    DEVICE_SALES_ACCOUNT = "4200"      # Revenue: Device sales/interest earnings
    GATEWAY_FEES_ACCOUNT = "5000"      # Expense: M-Pesa/Bank transaction fees

    @classmethod
    async def initialize_chart_of_accounts(cls, db: AsyncSession) -> None:
        """
        Seeds standard Sacco Accounts if they do not exist.
        """
        default_accounts = [
            {"code": cls.CASH_ACCOUNT, "name": "Cash & M-Pesa Bank Account", "type": "ASSET", "description": "Liquid cash and mobile payment reserves"},
            {"code": cls.LOAN_RECEIVABLE_ACCOUNT, "name": "Outstanding Loan Principal", "type": "ASSET", "description": "Principal amount owed by members on loans"},
            {"code": cls.DEVICE_RECEIVABLE_ACCOUNT, "name": "Device Financing Receivables", "type": "ASSET", "description": "Receivables from Lipa Mdogo Mdogo device sales"},
            {"code": cls.MEMBER_SAVINGS_ACCOUNT, "name": "Member Savings & Contributions", "type": "LIABILITY", "description": "Total savings deposited by welfare members"},
            {"code": cls.SHARE_CAPITAL_ACCOUNT, "name": "Member Share Capital", "type": "EQUITY", "description": "Individual shares held by members"},
            {"code": cls.INTEREST_INCOME_ACCOUNT, "name": "Loan Interest Income", "type": "REVENUE", "description": "Interest earned from member loans"},
            {"code": cls.PENALTY_INCOME_ACCOUNT, "name": "Penalty Interest Income", "type": "REVENUE", "description": "Fines and penalties collected on default/arrears"},
            {"code": cls.DEVICE_SALES_ACCOUNT, "name": "Device Financing Revenue", "type": "REVENUE", "description": "Earnings generated from device markup"},
            {"code": cls.GATEWAY_FEES_ACCOUNT, "name": "M-Pesa Transaction Expenses", "type": "EXPENSE", "description": "Fees charged by Safaricom Daraja API for STK push / B2C"}
        ]
        
        for acc in default_accounts:
            q = await db.execute(select(Account).filter(Account.code == acc["code"]))
            existing = q.scalars().first()
            if not existing:
                db.add(Account(
                    code=acc["code"],
                    name=acc["name"],
                    type=acc["type"],
                    description=acc["description"]
                ))
        await db.commit()

    @classmethod
    async def get_account_by_code(cls, db: AsyncSession, code: str) -> Account:
        q = await db.execute(select(Account).filter(Account.code == code))
        acc = q.scalars().first()
        if not acc:
            raise ValueError(f"Account code '{code}' not configured in Chart of Accounts.")
        return acc

    @classmethod
    async def post_journal_entry(
        cls, 
        db: AsyncSession, 
        entry_data: JournalEntryCreate, 
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Creates an immutable double-entry Journal Entry.
        Validates that Sum(Debits) == Sum(Credits).
        """
        # Additional safety validation
        total_debits = sum(line.debit for line in entry_data.lines)
        total_credits = sum(line.credit for line in entry_data.lines)
        if total_debits != total_credits:
            raise ValueError(f"Double-entry transaction out of balance. Debits ({total_debits}) != Credits ({total_credits})")

        journal = JournalEntry(
            member_id=entry_data.member_id,
            description=entry_data.description,
            reference_id=entry_data.reference_id,
            reference_type=entry_data.reference_type,
            posted_by=posted_by
        )
        db.add(journal)
        await db.flush() # Populate journal.id

        for line in entry_data.lines:
            ledger_line = GeneralLedger(
                journal_entry_id=journal.id,
                account_id=line.account_id,
                debit=line.debit,
                credit=line.credit
            )
            db.add(ledger_line)
            
        await db.flush()
        return journal

    @classmethod
    async def post_contribution(
        cls, 
        db: AsyncSession, 
        member_id: UUID, 
        amount: Decimal, 
        reference_id: UUID, 
        reference_type: str = "MPESA_DEPOSIT",
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Handles posting a member contribution deposit.
        Debit: Cash Account (+Asset)
        Credit: Member Savings Account (+Liability)
        """
        cash_acc = await cls.get_account_by_code(db, cls.CASH_ACCOUNT)
        savings_acc = await cls.get_account_by_code(db, cls.MEMBER_SAVINGS_ACCOUNT)
        
        entry = JournalEntryCreate(
            member_id=member_id,
            description=f"Contribution Deposit - Ref: {reference_id}",
            reference_id=reference_id,
            reference_type=reference_type,
            lines=[
                LedgerLineCreate(account_id=cash_acc.id, debit=amount, credit=Decimal("0.00")),
                LedgerLineCreate(account_id=savings_acc.id, debit=Decimal("0.00"), credit=amount)
            ]
        )
        return await cls.post_journal_entry(db, entry, posted_by)

    @classmethod
    async def post_loan_disbursement(
        cls,
        db: AsyncSession,
        member_id: UUID,
        loan_id: UUID,
        principal_amount: Decimal,
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Handles loan disbursement event.
        Debit: Outstanding Loans Receivable (+Asset)
        Credit: Cash Account (-Asset)
        """
        loan_rec_acc = await cls.get_account_by_code(db, cls.LOAN_RECEIVABLE_ACCOUNT)
        cash_acc = await cls.get_account_by_code(db, cls.CASH_ACCOUNT)
        
        entry = JournalEntryCreate(
            member_id=member_id,
            description=f"Loan Disbursement - Loan ID: {loan_id}",
            reference_id=loan_id,
            reference_type="LOAN_DISBURSEMENT",
            lines=[
                LedgerLineCreate(account_id=loan_rec_acc.id, debit=principal_amount, credit=Decimal("0.00")),
                LedgerLineCreate(account_id=cash_acc.id, debit=Decimal("0.00"), credit=principal_amount)
            ]
        )
        return await cls.post_journal_entry(db, entry, posted_by)

    @classmethod
    async def post_loan_repayment(
        cls,
        db: AsyncSession,
        member_id: UUID,
        loan_id: UUID,
        principal_paid: Decimal,
        interest_paid: Decimal,
        penalty_paid: Decimal = Decimal("0.00"),
        reference_id: Optional[UUID] = None,
        reference_type: str = "LOAN_REPAYMENT",
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Handles loan repayment event split.
        Debit: Cash Account (+Asset) - Total Paid
        Credit: Outstanding Loans Receivable (-Asset) - Principal Port
        Credit: Loan Interest Income (+Revenue) - Interest Port
        Credit: Penalty Income (+Revenue) - Penalty Port (if applicable)
        """
        total_payment = principal_paid + interest_paid + penalty_paid
        if total_payment <= 0:
            raise ValueError("Repayment amounts must sum to a positive decimal.")

        cash_acc = await cls.get_account_by_code(db, cls.CASH_ACCOUNT)
        loan_rec_acc = await cls.get_account_by_code(db, cls.LOAN_RECEIVABLE_ACCOUNT)
        interest_income_acc = await cls.get_account_by_code(db, cls.INTEREST_INCOME_ACCOUNT)
        penalty_income_acc = await cls.get_account_by_code(db, cls.PENALTY_INCOME_ACCOUNT)

        lines = [
            LedgerLineCreate(account_id=cash_acc.id, debit=total_payment, credit=Decimal("0.00"))
        ]

        if principal_paid > 0:
            lines.append(LedgerLineCreate(account_id=loan_rec_acc.id, debit=Decimal("0.00"), credit=principal_paid))
        if interest_paid > 0:
            lines.append(LedgerLineCreate(account_id=interest_income_acc.id, debit=Decimal("0.00"), credit=interest_paid))
        if penalty_paid > 0:
            lines.append(LedgerLineCreate(account_id=penalty_income_acc.id, debit=Decimal("0.00"), credit=penalty_paid))

        # Check balance validation (redundant safety)
        total_debit = sum(l.debit for l in lines)
        total_credit = sum(l.credit for l in lines)
        if total_debit != total_credit:
            # Adjust rounding differences
            diff = total_debit - total_credit
            if abs(diff) < Decimal("0.05"):
                lines[1].credit += diff

        entry = JournalEntryCreate(
            member_id=member_id,
            description=f"Loan Repayment - Loan ID: {loan_id}",
            reference_id=reference_id or loan_id,
            reference_type=reference_type,
            lines=lines
        )
        return await cls.post_journal_entry(db, entry, posted_by)

    @classmethod
    async def post_device_issuance(
        cls,
        db: AsyncSession,
        member_id: UUID,
        installment_id: UUID,
        total_cost: Decimal,
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Debit: Device Financing Receivable (+Asset)
        Credit: Device Financing Sales/Revenue (+Revenue)
        """
        device_rec_acc = await cls.get_account_by_code(db, cls.DEVICE_RECEIVABLE_ACCOUNT)
        sales_acc = await cls.get_account_by_code(db, cls.DEVICE_SALES_ACCOUNT)

        entry = JournalEntryCreate(
            member_id=member_id,
            description=f"Device Financing Issuance - ID: {installment_id}",
            reference_id=installment_id,
            reference_type="DEVICE_ISSUANCE",
            lines=[
                LedgerLineCreate(account_id=device_rec_acc.id, debit=total_cost, credit=Decimal("0.00")),
                LedgerLineCreate(account_id=sales_acc.id, debit=Decimal("0.00"), credit=total_cost)
            ]
        )
        return await cls.post_journal_entry(db, entry, posted_by)

    @classmethod
    async def post_device_payment(
        cls,
        db: AsyncSession,
        member_id: UUID,
        installment_id: UUID,
        amount: Decimal,
        reference_id: UUID,
        posted_by: Optional[UUID] = None
    ) -> JournalEntry:
        """
        Debit: Cash Account (+Asset)
        Credit: Device Financing Receivable (-Asset)
        """
        cash_acc = await cls.get_account_by_code(db, cls.CASH_ACCOUNT)
        device_rec_acc = await cls.get_account_by_code(db, cls.DEVICE_RECEIVABLE_ACCOUNT)

        entry = JournalEntryCreate(
            member_id=member_id,
            description=f"Device Financing Repayment - Ref: {reference_id}",
            reference_id=installment_id,
            reference_type="DEVICE_PAYMENT",
            lines=[
                LedgerLineCreate(account_id=cash_acc.id, debit=amount, credit=Decimal("0.00")),
                LedgerLineCreate(account_id=device_rec_acc.id, debit=Decimal("0.00"), credit=amount)
            ]
        )
        return await cls.post_journal_entry(db, entry, posted_by)

    @classmethod
    async def get_member_savings_balance(cls, db: AsyncSession, member_id: UUID) -> Decimal:
        """
        Calculates the member's current total contribution savings directly from double-entry ledger.
        Contributions (Liability): Sum(Credits) - Sum(Debits)
        """
        savings_acc = await cls.get_account_by_code(db, cls.MEMBER_SAVINGS_ACCOUNT)
        
        q = await db.execute(
            select(
                func.sum(GeneralLedger.credit).label("total_credit"),
                func.sum(GeneralLedger.debit).label("total_debit")
            )
            .join(JournalEntry)
            .filter(
                JournalEntry.member_id == member_id,
                GeneralLedger.account_id == savings_acc.id
            )
        )
        res = q.first()
        if not res or res.total_credit is None:
            return Decimal("0.00")
            
        credits = Decimal(str(res.total_credit or 0))
        debits = Decimal(str(res.total_debit or 0))
        return credits - debits

    @classmethod
    async def get_member_outstanding_loan_balance(cls, db: AsyncSession, member_id: UUID) -> Decimal:
        """
        Calculates the outstanding loan principal from general ledger lines.
        Principal Receivable (Asset): Sum(Debits) - Sum(Credits)
        """
        loan_rec_acc = await cls.get_account_by_code(db, cls.LOAN_RECEIVABLE_ACCOUNT)
        
        q = await db.execute(
            select(
                func.sum(GeneralLedger.debit).label("total_debit"),
                func.sum(GeneralLedger.credit).label("total_credit")
            )
            .join(JournalEntry)
            .filter(
                JournalEntry.member_id == member_id,
                GeneralLedger.account_id == loan_rec_acc.id
            )
        )
        res = q.first()
        if not res or res.total_debit is None:
            return Decimal("0.00")
            
        debits = Decimal(str(res.total_debit or 0))
        credits = Decimal(str(res.total_credit or 0))
        return debits - credits

    @classmethod
    async def get_member_device_balance(cls, db: AsyncSession, member_id: UUID) -> Decimal:
        """
        Calculates outstanding device balance.
        Receivable (Asset): Sum(Debits) - Sum(Credits)
        """
        device_rec_acc = await cls.get_account_by_code(db, cls.DEVICE_RECEIVABLE_ACCOUNT)
        
        q = await db.execute(
            select(
                func.sum(GeneralLedger.debit).label("total_debit"),
                func.sum(GeneralLedger.credit).label("total_credit")
            )
            .join(JournalEntry)
            .filter(
                JournalEntry.member_id == member_id,
                GeneralLedger.account_id == device_rec_acc.id
            )
        )
        res = q.first()
        if not res or res.total_debit is None:
            return Decimal("0.00")
            
        debits = Decimal(str(res.total_debit or 0))
        credits = Decimal(str(res.total_credit or 0))
        return debits - credits
