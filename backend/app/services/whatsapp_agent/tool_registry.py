import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

# Complete OpenAPI 3.0 Tool Schema Declarations for Brain 1 Financial Copilot
OPENAPI_TOOLS_DECLARATION: List[Dict[str, Any]] = [
    # 1. MEMBER SERVICE
    {
        "name": "getMemberProfile",
        "description": "Fetch biographical, membership date, status, and contact details for a member.",
        "category": "MemberService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."}
            },
            "required": []
        }
    },
    {
        "name": "searchMembers",
        "description": "Search members by name, ID number, or phone. Restricted to Treasurer/Admin.",
        "category": "MemberService",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search keyword (name, phone, or ID)."},
                "status": {"type": "string", "description": "Filter by status e.g. APPROVED, PENDING"}
            },
            "required": ["query"]
        }
    },
    {
        "name": "getMemberBalance",
        "description": "Retrieve total share capital, savings balance, loan balance, and deposit balances.",
        "category": "MemberService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."}
            },
            "required": []
        }
    },
    {
        "name": "getContributionHistory",
        "description": "Fetch recent deposit/welfare contributions for a member.",
        "category": "MemberService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."},
                "limit": {"type": "integer", "description": "Maximum number of transactions to return (default 10)."}
            },
            "required": []
        }
    },
    {
        "name": "getMemberLoans",
        "description": "Fetch active, approved, or historical loans associated with a member.",
        "category": "MemberService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."}
            },
            "required": []
        }
    },

    # 2. LOAN SERVICE
    {
        "name": "getLoanDetails",
        "description": "Retrieve complete breakdown of active, overdue, or approved loans for a member.",
        "category": "LoanService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."}
            },
            "required": []
        }
    },
    {
        "name": "getLoanEligibility",
        "description": "Calculates member loan eligibility based on 3x savings multiplier and active arrears status.",
        "category": "LoanService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."}
            },
            "required": []
        }
    },
    {
        "name": "calculateLoanRepayment",
        "description": "Computes exact monthly installment, total interest, and total repayable using reducing balance formula.",
        "category": "LoanService",
        "parameters": {
            "type": "object",
            "properties": {
                "principal": {"type": "number", "description": "Loan principal amount in KES."},
                "interest_rate_annual": {"type": "number", "description": "Annual interest rate percentage e.g. 12.0 for 12%."},
                "period_months": {"type": "integer", "description": "Repayment period in months."}
            },
            "required": ["principal", "interest_rate_annual", "period_months"]
        }
    },
    {
        "name": "simulateLoan",
        "description": "Evaluates a hypothetical loan against member's current savings and eligibility.",
        "category": "LoanService",
        "parameters": {
            "type": "object",
            "properties": {
                "principal": {"type": "number", "description": "Hypothetical loan principal amount."},
                "period_months": {"type": "integer", "description": "Proposed period in months."}
            },
            "required": ["principal", "period_months"]
        }
    },
    {
        "name": "getOverdueLoans",
        "description": "Lists active loans past due date with accumulated penalties (Restricted to Treasurer/Admin).",
        "category": "LoanService",
        "parameters": {
            "type": "object",
            "properties": {
                "days_overdue_min": {"type": "integer", "description": "Minimum days overdue threshold."}
            },
            "required": []
        }
    },

    # 3. CONTRIBUTION SERVICE
    {
        "name": "getMembersInArrears",
        "description": "Identifies members missing mandatory monthly contributions. Restricted to Treasurer/Admin.",
        "category": "ContributionService",
        "parameters": {
            "type": "object",
            "properties": {
                "min_months_missed": {"type": "integer", "description": "Minimum months missed (default 1)."}
            },
            "required": []
        }
    },

    # 4. FINANCE SERVICE
    {
        "name": "getFinancialRatios",
        "description": "Calculates Liquidity Ratio, PAR (Portfolio at Risk), and Capital Adequacy Ratio. Restricted to Treasurer/Admin.",
        "category": "FinanceService",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },

    # 5. REPORTING SERVICE
    {
        "name": "generateMemberStatement",
        "description": "Generates detailed double-entry ledger statement for a specified date range.",
        "category": "ReportingService",
        "parameters": {
            "type": "object",
            "properties": {
                "member_id": {"type": "string", "description": "UUID of the member."},
                "start_date": {"type": "string", "description": "Start date (YYYY-MM-DD)."},
                "end_date": {"type": "string", "description": "End date (YYYY-MM-DD)."}
            },
            "required": []
        }
    },

    # 6. DASHBOARD SERVICE
    {
        "name": "getDashboardMetrics",
        "description": "High-level KPI summary (Active Members, Total Loan Portfolio, Total Savings, PAR > 30). Restricted to Treasurer/Admin.",
        "category": "DashboardService",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },

    # 7. ANALYTICS SERVICE
    {
        "name": "financialSummary",
        "description": "Aggregates financial metrics (contributions, loans, interest, repayments) across flexible date ranges and grouping dimensions.",
        "category": "AnalyticsService",
        "parameters": {
            "type": "object",
            "properties": {
                "metric": {
                    "type": "string",
                    "enum": ["contributions", "loans", "repayments", "interest", "penalties", "revenue"],
                    "description": "Financial metric to aggregate."
                },
                "start_date": {"type": "string", "description": "Start date (YYYY-MM-DD)."},
                "end_date": {"type": "string", "description": "End date (YYYY-MM-DD)."},
                "group_by": {
                    "type": "string",
                    "enum": ["day", "week", "month", "quarter", "year"],
                    "description": "Grouping dimension."
                }
            },
            "required": ["metric"]
        }
    },

    # 8. COMPARISON SERVICE
    {
        "name": "comparePeriods",
        "description": "Compares financial metrics between two distinct time windows and calculates growth percentage & trend direction.",
        "category": "ComparisonService",
        "parameters": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "description": "Financial metric to compare e.g. contributions, loans."},
                "current_period": {
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Start date (YYYY-MM-DD)"},
                        "end_date": {"type": "string", "description": "End date (YYYY-MM-DD)"}
                    },
                    "required": ["start_date", "end_date"]
                },
                "previous_period": {
                    "type": "object",
                    "properties": {
                        "start_date": {"type": "string", "description": "Start date (YYYY-MM-DD)"},
                        "end_date": {"type": "string", "description": "End date (YYYY-MM-DD)"}
                    },
                    "required": ["start_date", "end_date"]
                }
            },
            "required": ["metric", "current_period", "previous_period"]
        }
    },

    # 9. RISK INTELLIGENCE SERVICE
    {
        "name": "getHighRiskLoans",
        "description": "Identifies active loans flagged with high default probability or low savings ratio backing. Restricted to Admin.",
        "category": "RiskIntelligenceService",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
]

class ToolRegistry:
    """
    Registry providing OpenAPI declarations and provider-agnostic adapters for LLM function calling.
    """

    @classmethod
    def get_openapi_declarations(cls) -> List[Dict[str, Any]]:
        return OPENAPI_TOOLS_DECLARATION

    @classmethod
    def get_openai_tools(cls) -> List[Dict[str, Any]]:
        """
        Formats tools for OpenAI v1.0+ SDK `tools` parameter.
        """
        tools = []
        for tool in OPENAPI_TOOLS_DECLARATION:
            tools.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["parameters"]
                }
            })
        return tools

    @classmethod
    def get_gemini_tools(cls) -> List[Dict[str, Any]]:
        """
        Formats function declarations for Google Gemini SDK `tools` parameter.
        """
        declarations = []
        for tool in OPENAPI_TOOLS_DECLARATION:
            declarations.append({
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["parameters"]
            })
        return [{"function_declarations": declarations}]

    @classmethod
    def get_category_for_tool(cls, tool_name: str) -> str:
        for tool in OPENAPI_TOOLS_DECLARATION:
            if tool["name"] == tool_name:
                return tool.get("category", "MemberService")
        return "MemberService"
