"""Curated SAP Business One menu-navigation reference.

Standard B1 client menu paths for the most-asked-about windows. Navigation
questions ("where do I find X", "how do I open Y") are answered with the
exact path first — in extractive mode directly, in LLM mode via the prompt.
"""

from __future__ import annotations

# name, path, keywords (lowercase substrings), optional note
NAV: list[dict] = [
    {"name": "Business Partner Master Data",
     "path": "Modules > Business Partners > Business Partner Master Data",
     "keys": ["business partner", "bp master", "customer master", "vendor master",
              "supplier master", "cardcode", "ocrd"],
     "note": "On SAP B1 9.3+ it also appears under Modules > CRM > Business Partner Master Data."},
    {"name": "Item Master Data",
     "path": "Modules > Inventory > Item Master Data",
     "keys": ["item master", "itemcode", "oitm", "material master"]},
    {"name": "Sales Quotation", "path": "Modules > Sales – A/R > Sales Quotation",
     "keys": ["sales quotation", "quotation", "oqut"]},
    {"name": "Sales Order", "path": "Modules > Sales – A/R > Sales Order",
     "keys": ["sales order", "ordr"]},
    {"name": "Delivery", "path": "Modules > Sales – A/R > Delivery",
     "keys": ["delivery", "odln"]},
    {"name": "A/R Invoice", "path": "Modules > Sales – A/R > A/R Invoice",
     "keys": ["ar invoice", "a/r invoice", "sales invoice", "oinv", "customer invoice"]},
    {"name": "A/R Credit Memo", "path": "Modules > Sales – A/R > A/R Credit Memo",
     "keys": ["credit memo", "credit note", "orin"]},
    {"name": "Purchase Order", "path": "Modules > Purchasing – A/P > Purchase Order",
     "keys": ["purchase order", "opor"]},
    {"name": "Goods Receipt PO", "path": "Modules > Purchasing – A/P > Goods Receipt PO",
     "keys": ["goods receipt po", "grpo", "opdn", "receive goods"]},
    {"name": "A/P Invoice", "path": "Modules > Purchasing – A/P > A/P Invoice",
     "keys": ["ap invoice", "a/p invoice", "purchase invoice", "vendor invoice", "opch"]},
    {"name": "Incoming Payments", "path": "Modules > Banking > Incoming Payments > Incoming Payments",
     "keys": ["incoming payment", "receive payment", "orct", "customer payment"]},
    {"name": "Outgoing Payments", "path": "Modules > Banking > Outgoing Payments > Outgoing Payments",
     "keys": ["outgoing payment", "ovpm", "vendor payment", "pay vendor"]},
    {"name": "Payment Wizard", "path": "Modules > Banking > Payment Wizard",
     "keys": ["payment wizard", "payment run"]},
    {"name": "Journal Entry", "path": "Modules > Financials > Journal Entry",
     "keys": ["journal entry", "manual journal", "ojdt", "posting"]},
    {"name": "Chart of Accounts", "path": "Modules > Financials > Chart of Accounts",
     "keys": ["chart of accounts", "gl account", "oact", "coa"]},
    {"name": "Exchange Rates", "path": "Administration > Exchange Rates and Indexes",
     "keys": ["exchange rate", "currency rate", "rate table"]},
    {"name": "Inventory Transfer",
     "path": "Modules > Inventory > Inventory Transactions > Inventory Transfer",
     "keys": ["inventory transfer", "stock transfer", "warehouse transfer"]},
    {"name": "Goods Receipt / Goods Issue",
     "path": "Modules > Inventory > Inventory Transactions > Goods Receipt / Goods Issue",
     "keys": ["goods issue", "goods receipt (inventory)", "stock adjustment"]},
    {"name": "Price Lists", "path": "Modules > Inventory > Price Lists > Price Lists",
     "keys": ["price list", "pricing", "opln"]},
    {"name": "Bill of Materials", "path": "Modules > Production > Bill of Materials",
     "keys": ["bill of materials", "bom", "oitt"]},
    {"name": "Production Order", "path": "Modules > Production > Production Order",
     "keys": ["production order", "owor", "work order"]},
    {"name": "MRP Wizard", "path": "Modules > MRP > MRP Wizard",
     "keys": ["mrp"]},
    {"name": "Service Call", "path": "Modules > Service > Service Call",
     "keys": ["service call", "oscl"]},
    {"name": "Sales Opportunity", "path": "Modules > Opportunities > Opportunity",
     "keys": ["opportunity", "pipeline", "oopr"]},
    {"name": "Activity", "path": "Modules > Business Partners > Activity",
     "keys": ["activity", "oclg", "meeting", "follow-up"],
     "note": "On SAP B1 9.3+ also under Modules > CRM > Activity."},
    {"name": "Query Generator", "path": "Tools > Queries > Query Generator",
     "keys": ["query generator", "write a query", "create query", "sql query tool"]},
    {"name": "Query Manager", "path": "Tools > Queries > Query Manager",
     "keys": ["query manager", "saved queries"]},
    {"name": "User-Defined Fields (UDF)",
     "path": "Tools > Customization Tools > User-Defined Fields – Management",
     "keys": ["user-defined field", "user defined field", "udf", "add field"]},
    {"name": "User-Defined Tables (UDT)",
     "path": "Tools > Customization Tools > User-Defined Tables – Setup",
     "keys": ["user-defined table", "user defined table", "udt"]},
    {"name": "User-Defined Values (Formatted Search)",
     "path": "Tools > Customization Tools > User-Defined Values – Setup",
     "keys": ["user-defined value", "user defined value", "formatted search", "udv"],
     "note": "Open the target field first, then press Shift+F2."},
    {"name": "Approval Process (Templates & Stages)",
     "path": "Administration > Approval Process > Approval Templates / Approval Stages",
     "keys": ["approval", "approval template", "approval stage", "approval process"]},
    {"name": "Alerts Management", "path": "Administration > Alerts Management",
     "keys": ["alert", "alerts management"]},
    {"name": "General Authorizations",
     "path": "Administration > System Initialization > Authorizations > General Authorizations",
     "keys": ["authorization", "permissions", "user rights"]},
    {"name": "Users Setup", "path": "Administration > Setup > General > Users",
     "keys": ["users setup", "create user", "user account"]},
    {"name": "Document Settings",
     "path": "Administration > System Initialization > Document Settings",
     "keys": ["document settings", "document numbering defaults"]},
    {"name": "Document Numbering",
     "path": "Administration > System Initialization > Document Numbering",
     "keys": ["document numbering", "numbering series"]},
    {"name": "Posting Periods",
     "path": "Administration > System Initialization > Posting Periods",
     "keys": ["posting period", "fiscal period", "period"]},
    {"name": "Company Details",
     "path": "Administration > System Initialization > Company Details",
     "keys": ["company details", "company settings"]},
    {"name": "Warehouses Setup", "path": "Administration > Setup > Inventory > Warehouses",
     "keys": ["warehouse setup", "define warehouse", "owhs"]},
    {"name": "Item Groups Setup", "path": "Administration > Setup > Inventory > Item Groups",
     "keys": ["item group", "oitb"]},
    {"name": "BP Groups Setup",
     "path": "Administration > Setup > Business Partners > Business Partner Groups",
     "keys": ["bp group", "customer group", "vendor group", "ocrg"]},
    {"name": "Payment Terms Setup",
     "path": "Administration > Setup > Business Partners > Payment Terms",
     "keys": ["payment terms", "octg"]},
    {"name": "Sales Employees Setup",
     "path": "Administration > Setup > General > Sales Employees/Buyers",
     "keys": ["sales employee", "salesperson", "oslp"]},
    {"name": "Report and Layout Manager (Crystal)",
     "path": "Administration > Setup > General > Report and Layout Manager",
     "keys": ["layout manager", "crystal layout", "print layout", "report layout"]},
    {"name": "Customer Receivables Aging",
     "path": "Modules > Reports > Financials > Accounting > Aging > Customer Receivables Aging",
     "keys": ["receivables aging", "customer aging", "ar aging", "aging report"]},
    {"name": "System Information (find table/field names)",
     "path": "View > System Information",
     "keys": ["system information", "table name", "field name", "which table"],
     "note": "Then hover any field — the table and column appear in the status bar."},
]

# Words that signal the user is asking WHERE something lives in the GUI.
_NAV_INTENT = ("where", "find", "open", "navigate", "path", "menu", "access",
               "locate", "get to", "go to", "اين", "أين", "وين", "افتح", "مسار", "اوصل")


def _expanded(question: str) -> str:
    """Lowercased question plus Arabic→English translations for matching."""
    from app.retriever import _AR_TERMS, tokenize
    q = question.lower()
    extra = []
    for tok in tokenize(q):
        extra.extend(_AR_TERMS.get(tok, ()))
    return q + " " + " ".join(extra)


def has_nav_intent(question: str) -> bool:
    q = _expanded(question)
    return any(w in q for w in _NAV_INTENT)


def find_nav(question: str, limit: int = 3) -> list[dict]:
    q = _expanded(question)
    scored: list[tuple[int, dict]] = []
    for entry in NAV:
        hits = [k for k in entry["keys"] if k in q]
        if hits:
            scored.append((max(len(k) for k in hits), entry))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [e for _, e in scored[:limit]]


def nav_context(question: str) -> tuple[str, list[dict]]:
    """(prompt block, matches). Matches only returned on nav intent or strong hit."""
    matches = find_nav(question)
    if not matches:
        return "", []
    if not has_nav_intent(question):
        # still give the LLM the reference, but only for the top match
        matches = matches[:1]
    lines = ["VERIFIED SAP B1 MENU PATHS (standard client navigation):"]
    for m in matches:
        note = f" ({m['note']})" if m.get("note") else ""
        lines.append(f"- {m['name']}: {m['path']}{note}")
    return "\n".join(lines), matches
