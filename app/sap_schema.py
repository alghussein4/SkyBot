"""Curated SAP Business One schema reference.

This is the prototype stand-in for the live `get_schema` tool described in
the SkyBot architecture. In production this module is replaced by a query
against SYS.TABLE_COLUMNS on the customer's HANA instance (read-only user),
which also surfaces UDFs (U_*) and UDTs (@*). Until then, this curated map
of the most-used standard tables keeps SQL answers grounded in real names.
"""

from __future__ import annotations

SAP_B1_SCHEMA: dict[str, dict] = {
    "OCRD": {"desc": "Business Partners (customers, vendors, leads) — master data",
             "cols": {"CardCode": "BP code (PK)", "CardName": "BP name",
                      "CardType": "C=Customer, S=Supplier, L=Lead", "GroupCode": "BP group (OCRG)",
                      "Balance": "current account balance", "Phone1": "phone",
                      "E_Mail": "email", "SlpCode": "sales employee (OSLP)",
                      "GroupNum": "payment terms (OCTG)", "Currency": "BP currency",
                      "ValidFor": "active Y/N", "CreateDate": "creation date"}},
    "CRD1": {"desc": "BP addresses (child of OCRD)",
             "cols": {"CardCode": "BP code", "Address": "address ID", "AdresType": "B=BillTo, S=ShipTo",
                      "Street": "street", "City": "city", "Country": "country"}},
    "OINV": {"desc": "A/R Invoices — header",
             "cols": {"DocEntry": "internal key (PK)", "DocNum": "document number",
                      "CardCode": "customer (OCRD)", "CardName": "customer name",
                      "DocDate": "posting date", "DocDueDate": "due date", "TaxDate": "document date",
                      "DocTotal": "document total", "VatSum": "tax total", "PaidToDate": "amount paid",
                      "DocStatus": "O=Open, C=Closed", "CANCELED": "Y/N", "SlpCode": "sales employee",
                      "DocCur": "currency", "DocRate": "exchange rate", "Comments": "remarks"}},
    "INV1": {"desc": "A/R Invoice — rows (child of OINV)",
             "cols": {"DocEntry": "parent OINV.DocEntry", "LineNum": "row number",
                      "ItemCode": "item (OITM)", "Dscription": "row description (note spelling)",
                      "Quantity": "quantity", "Price": "unit price after discount",
                      "LineTotal": "row total", "WhsCode": "warehouse (OWHS)",
                      "OcrCode": "cost center/distribution rule", "BaseEntry": "base doc DocEntry",
                      "BaseType": "base object type (e.g. 15=Delivery)"}},
    "ORIN": {"desc": "A/R Credit Memos — header (rows in RIN1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "customer",
                      "DocDate": "posting date", "DocTotal": "total", "DocStatus": "O/C"}},
    "ODLN": {"desc": "Deliveries — header (rows in DLN1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "customer",
                      "DocDate": "posting date", "DocStatus": "O/C"}},
    "ORDR": {"desc": "Sales Orders — header",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "customer",
                      "DocDate": "posting date", "DocDueDate": "delivery date",
                      "DocTotal": "total", "DocStatus": "O=Open, C=Closed", "CANCELED": "Y/N"}},
    "RDR1": {"desc": "Sales Order — rows (child of ORDR)",
             "cols": {"DocEntry": "parent ORDR.DocEntry", "LineNum": "row", "ItemCode": "item",
                      "Quantity": "ordered qty", "OpenQty": "open qty", "Price": "unit price",
                      "LineTotal": "row total", "ShipDate": "row delivery date", "WhsCode": "warehouse"}},
    "OQUT": {"desc": "Sales Quotations — header (rows in QUT1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "customer",
                      "DocDate": "date", "DocTotal": "total", "DocStatus": "O/C"}},
    "OPCH": {"desc": "A/P Invoices — header (rows in PCH1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "vendor (OCRD)",
                      "DocDate": "posting date", "DocDueDate": "due date", "DocTotal": "total",
                      "PaidToDate": "paid", "DocStatus": "O/C"}},
    "OPOR": {"desc": "Purchase Orders — header (rows in POR1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "vendor",
                      "DocDate": "date", "DocDueDate": "delivery date", "DocTotal": "total",
                      "DocStatus": "O/C"}},
    "OPDN": {"desc": "Goods Receipt PO (GRPO) — header (rows in PDN1)",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "CardCode": "vendor",
                      "DocDate": "posting date", "DocStatus": "O/C"}},
    "OITM": {"desc": "Items — master data",
             "cols": {"ItemCode": "item code (PK)", "ItemName": "item name",
                      "ItmsGrpCod": "item group (OITB)", "OnHand": "in stock (all whs)",
                      "IsCommited": "committed", "OnOrder": "ordered", "AvgPrice": "average cost",
                      "InvntItem": "inventory item Y/N", "SellItem": "sales item Y/N",
                      "PrchseItem": "purchase item Y/N", "CardCode": "preferred vendor"}},
    "OITW": {"desc": "Item quantities per warehouse",
             "cols": {"ItemCode": "item", "WhsCode": "warehouse", "OnHand": "in stock",
                      "IsCommited": "committed", "OnOrder": "ordered", "AvgPrice": "whs avg cost"}},
    "OITB": {"desc": "Item groups",
             "cols": {"ItmsGrpCod": "group code (PK)", "ItmsGrpNam": "group name"}},
    "OWHS": {"desc": "Warehouses",
             "cols": {"WhsCode": "warehouse code (PK)", "WhsName": "name", "Location": "location (OLCT)"}},
    "OSLP": {"desc": "Sales employees",
             "cols": {"SlpCode": "code (PK)", "SlpName": "name", "Commission": "commission %"}},
    "OCRG": {"desc": "Business partner groups",
             "cols": {"GroupCode": "code (PK)", "GroupName": "name", "GroupType": "C/S"}},
    "OJDT": {"desc": "Journal Entries — header",
             "cols": {"TransId": "transaction id (PK)", "RefDate": "posting date",
                      "TransType": "origin object type (13=AR Inv, 18=AP Inv...)",
                      "BaseRef": "base doc number", "Memo": "remarks"}},
    "JDT1": {"desc": "Journal Entry — rows",
             "cols": {"TransId": "parent OJDT.TransId", "Line_ID": "row", "Account": "GL account (OACT.AcctCode)",
                      "ShortName": "BP or account", "Debit": "debit amount", "Credit": "credit amount",
                      "RefDate": "posting date", "ProfitCode": "cost center"}},
    "OACT": {"desc": "Chart of Accounts",
             "cols": {"AcctCode": "account code (PK)", "AcctName": "account name",
                      "CurrTotal": "balance", "Postable": "postable Y/N", "GroupMask": "drawer"}},
    "ORCT": {"desc": "Incoming Payments — header (rows in RCT2)",
             "cols": {"DocNum": "doc number", "DocEntry": "PK", "CardCode": "customer",
                      "DocDate": "date", "DocTotal": "total", "Canceled": "Y/N"}},
    "OVPM": {"desc": "Outgoing Payments — header (rows in VPM2)",
             "cols": {"DocNum": "doc number", "DocEntry": "PK", "CardCode": "vendor",
                      "DocDate": "date", "DocTotal": "total", "Canceled": "Y/N"}},
    "OWOR": {"desc": "Production Orders",
             "cols": {"DocEntry": "PK", "DocNum": "doc number", "ItemCode": "parent item",
                      "PlannedQty": "planned qty", "CmpltQty": "completed qty",
                      "Status": "P=Planned, R=Released, L=Closed", "PostDate": "order date"}},
    "OITT": {"desc": "Bill of Materials — header (rows in ITT1)",
             "cols": {"Code": "parent item code", "Qauntity": "BOM qty (note spelling)",
                      "TreeType": "P=Production, S=Sales, T=Template"}},
}

# Keyword → tables routing for attaching schema context to SQL-ish questions.
_KEYWORD_TABLES = {
    "invoice": ["OINV", "INV1", "OPCH"], "invoices": ["OINV", "INV1", "OPCH"],
    "credit": ["ORIN"], "delivery": ["ODLN"], "deliveries": ["ODLN"],
    "sales order": ["ORDR", "RDR1"], "order": ["ORDR", "RDR1", "OPOR"],
    "quotation": ["OQUT"], "purchase": ["OPCH", "OPOR", "OPDN"],
    "grpo": ["OPDN"], "goods receipt": ["OPDN"],
    "customer": ["OCRD", "OINV"], "vendor": ["OCRD", "OPCH"], "supplier": ["OCRD", "OPCH"],
    "business partner": ["OCRD", "CRD1", "OCRG"], "bp ": ["OCRD"],
    "item": ["OITM", "OITW", "OITB"], "stock": ["OITM", "OITW", "OWHS"],
    "inventory": ["OITM", "OITW", "OWHS"], "warehouse": ["OWHS", "OITW"],
    "journal": ["OJDT", "JDT1", "OACT"], "account": ["OACT", "JDT1"],
    "gl ": ["OACT", "OJDT", "JDT1"], "ledger": ["OACT", "JDT1"],
    "payment": ["ORCT", "OVPM"], "incoming": ["ORCT"], "outgoing": ["OVPM"],
    "production": ["OWOR", "OITT"], "bom": ["OITT"],
    "sales employee": ["OSLP"], "salesperson": ["OSLP"],
    "aging": ["OINV", "OCRD"], "receivable": ["OINV", "OCRD"], "payable": ["OPCH", "OCRD"],
}

_SQL_MARKERS = ("sql", "query", "select", "hana", "join", "table", "report",
                "قاعدة", "استعلام")  # basic Arabic support


def looks_like_sql_question(question: str) -> bool:
    q = question.lower()
    return any(m in q for m in _SQL_MARKERS) or any(t.lower() in q for t in SAP_B1_SCHEMA)


def find_relevant_tables(question: str, limit: int = 6) -> list[str]:
    q = question.lower()
    found: list[str] = []
    # Explicit table mentions win.
    for table in SAP_B1_SCHEMA:
        if table.lower() in q and table not in found:
            found.append(table)
    for keyword, tables in _KEYWORD_TABLES.items():
        if keyword in q:
            for t in tables:
                if t not in found:
                    found.append(t)
    return found[:limit]


def schema_context(question: str) -> tuple[str, list[str]]:
    """Return (schema text block for the prompt, list of table names used)."""
    if not looks_like_sql_question(question):
        return "", []
    tables = find_relevant_tables(question)
    if not tables:
        return "", []
    lines = ["VERIFIED SAP B1 SCHEMA REFERENCE (standard tables — use ONLY these names):"]
    for t in tables:
        info = SAP_B1_SCHEMA[t]
        cols = ", ".join(f"{c} ({d})" for c, d in info["cols"].items())
        lines.append(f"- {t}: {info['desc']}. Columns: {cols}")
    return "\n".join(lines), tables
