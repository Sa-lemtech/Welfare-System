import os
from decimal import Decimal
from datetime import datetime
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

from app.models.database_models import Member, Loan, JournalEntry, GeneralLedger, Account
from app.services.ledger_engine import LedgerEngine

class StatementEngine:
    STATIC_DIR = "/backend/static/statements"

    @classmethod
    def ensure_static_dir(cls) -> None:
        """
        Creates static output folder if it doesn't exist.
        """
        if not os.path.exists(cls.STATIC_DIR):
            os.makedirs(cls.STATIC_DIR, exist_ok=True)

    @classmethod
    async def generate_member_statement(
        cls, 
        db: AsyncSession, 
        member_id: UUID
    ) -> str:
        """
        Generates a professional PDF statement for a member's contributions and loan history.
        Returns the absolute filepath to the saved PDF.
        """
        cls.ensure_static_dir()

        # 1. Fetch Member Context
        member_q = await db.execute(select(Member).filter(Member.id == member_id))
        member = member_q.scalars().first()
        if not member:
            raise ValueError("Member not found.")

        # 2. Fetch Contributions / Savings Ledger History
        savings_acc = await LedgerEngine.get_account_by_code(db, LedgerEngine.MEMBER_SAVINGS_ACCOUNT)
        ledger_q = await db.execute(
            select(GeneralLedger)
            .join(JournalEntry)
            .filter(
                JournalEntry.member_id == member_id,
                GeneralLedger.account_id == savings_acc.id
            )
            .order_by(JournalEntry.entry_date.desc())
        )
        ledger_lines = ledger_q.scalars().all()

        # Calculate savings summaries
        total_savings = await LedgerEngine.get_member_savings_balance(db, member_id)

        # 3. Fetch Active / Paid Loan Details
        loans_q = await db.execute(
            select(Loan)
            .filter(Loan.member_id == member_id)
            .order_by(Loan.created_at.desc())
        )
        loans = loans_q.scalars().all()

        # File Setup
        filename = f"statement_{member.phone_number.replace('+', '')}_{int(datetime.utcnow().timestamp())}.pdf"
        filepath = os.path.join(cls.STATIC_DIR, filename)
        
        doc = SimpleDocTemplate(
            filepath,
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36
        )

        styles = getSampleStyleSheet()
        
        # Custom Typography
        title_style = ParagraphStyle(
            'DocTitle',
            parent=styles['Heading1'],
            fontName='Helvetica-Bold',
            fontSize=22,
            textColor=colors.HexColor('#0F172A'), # Charcoal / Slate
            spaceAfter=6
        )

        header_style = ParagraphStyle(
            'HeaderMeta',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            textColor=colors.HexColor('#475569'),
            leading=14
        )

        section_heading = ParagraphStyle(
            'SectionHeading',
            parent=styles['Heading2'],
            fontName='Helvetica-Bold',
            fontSize=14,
            textColor=colors.HexColor('#1E293B'),
            spaceBefore=14,
            spaceAfter=8
        )

        body_bold = ParagraphStyle(
            'BodyBold',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=9,
            textColor=colors.HexColor('#0F172A')
        )

        body_normal = ParagraphStyle(
            'BodyNormal',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=9,
            textColor=colors.HexColor('#334155'),
            leading=12
        )

        table_header = ParagraphStyle(
            'TableHeader',
            parent=styles['Normal'],
            fontName='Helvetica-Bold',
            fontSize=9,
            textColor=colors.white
        )

        story = []

        # Header - Brand & Document Title
        story.append(Paragraph("<b>WELFARE SACCO MANAGEMENT SYSTEM</b>", title_style))
        story.append(Paragraph("Official Financial Statement & Member Summary", ParagraphStyle('Sub', parent=styles['Normal'], fontSize=10, textColor=colors.HexColor('#2563EB'))))
        story.append(Spacer(1, 15))

        # Member Details & Metadata Grid
        meta_data = [
            [
                Paragraph(f"<b>Member Name:</b> {member.full_name}", header_style),
                Paragraph(f"<b>Statement Date:</b> {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}", header_style)
            ],
            [
                Paragraph(f"<b>WhatsApp Number:</b> {member.phone_number}", header_style),
                Paragraph(f"<b>Status:</b> {member.status.upper()}", header_style)
            ],
            [
                Paragraph(f"<b>Total Contribution Balance:</b> KES {total_savings:,.2f}", header_style),
                Paragraph(f"<b>Member ID:</b> {str(member.id)[:18].upper()}...", header_style)
            ]
        ]
        
        meta_table = Table(meta_data, colWidths=[4 * inch, 3.5 * inch])
        meta_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#F8FAFC')),
            ('PADDING', (0,0), (-1,-1), 8),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#E2E8F0')),
            ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#F1F5F9'))
        ]))
        story.append(meta_table)
        story.append(Spacer(1, 15))

        # Savings / Contributions Ledger Section
        story.append(Paragraph("Savings & Contributions Ledger", section_heading))
        
        contrib_headers = [
            Paragraph("Date", table_header),
            Paragraph("Description", table_header),
            Paragraph("Reference Type", table_header),
            Paragraph("Debit", table_header),
            Paragraph("Credit", table_header)
        ]
        
        contrib_data = [contrib_headers]
        
        for line in ledger_lines:
            contrib_data.append([
                Paragraph(line.journal_entry.entry_date.strftime('%Y-%m-%d'), body_normal),
                Paragraph(line.journal_entry.description, body_normal),
                Paragraph(line.journal_entry.reference_type or "N/A", body_normal),
                Paragraph(f"KES {line.debit:,.2f}" if line.debit > 0 else "-", body_normal),
                Paragraph(f"KES {line.credit:,.2f}" if line.credit > 0 else "-", body_normal)
            ])
            
        if len(ledger_lines) == 0:
            contrib_data.append([Paragraph("No contribution ledger records found.", body_normal), "", "", "", ""])

        contrib_table = Table(contrib_data, colWidths=[1.1 * inch, 2.5 * inch, 1.4 * inch, 1.25 * inch, 1.25 * inch])
        contrib_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
            ('PADDING', (0,0), (-1,-1), 6),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CBD5E1')),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F8FAFC')])
        ]))
        story.append(contrib_table)
        story.append(Spacer(1, 15))

        # Loans & Repayments Ledger Section
        story.append(Paragraph("Loan Account Statements", section_heading))
        
        loan_headers = [
            Paragraph("Issued Date", table_header),
            Paragraph("Loan Ref", table_header),
            Paragraph("Principal", table_header),
            Paragraph("O/S Principal", table_header),
            Paragraph("O/S Interest", table_header),
            Paragraph("Status", table_header)
        ]
        
        loan_data = [loan_headers]
        
        for l in loans:
            loan_data.append([
                Paragraph(l.created_at.strftime('%Y-%m-%d'), body_normal),
                Paragraph(str(l.id)[:8].upper(), body_normal),
                Paragraph(f"KES {l.principal_amount:,.2f}", body_normal),
                Paragraph(f"KES {l.outstanding_principal:,.2f}", body_normal),
                Paragraph(f"KES {l.outstanding_interest:,.2f}", body_normal),
                Paragraph(f"<b>{l.status}</b>", ParagraphStyle('Stat', parent=body_normal, textColor=colors.HexColor('#DC2626') if l.status == 'OVERDUE' else colors.HexColor('#16A34A') if l.status == 'FULLY_PAID' else colors.HexColor('#2563EB')))
            ])
            
        if len(loans) == 0:
            loan_data.append([Paragraph("No loan accounts recorded.", body_normal), "", "", "", "", ""])

        loan_table = Table(loan_data, colWidths=[1.1 * inch, 1.2 * inch, 1.3 * inch, 1.3 * inch, 1.3 * inch, 1.3 * inch])
        loan_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#1E293B')),
            ('PADDING', (0,0), (-1,-1), 6),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#CBD5E1')),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, colors.HexColor('#F8FAFC')])
        ]))
        story.append(loan_table)
        story.append(Spacer(1, 20))

        # Bottom footer disclaimer
        disclaimer_style = ParagraphStyle(
            'FooterDisc',
            parent=styles['Normal'],
            fontName='Helvetica-Oblique',
            fontSize=8,
            textColor=colors.HexColor('#64748B'),
            alignment=1 # Center
        )
        story.append(Paragraph("This statement is a system-generated document reflecting double-entry records maintained by the Sacco Treasury. If you notice discrepancies, contact member support immediately.", disclaimer_style))

        # Build Document
        doc.build(story)
        
        # Return path relative to project or absolute
        return filepath
