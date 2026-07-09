"""Heuristic parser that turns raw OCR text from a grocery receipt into
structured data: store name, purchase date, line items, subtotal/tax/total.

Receipt layouts vary wildly across stores, and OCR introduces its own
noise, so this is deliberately a best-effort pass. The web UI always
shows the parsed result in an editable form before saving so a user can
fix anything the heuristics got wrong.
"""
import re
from datetime import date

from dateutil import parser as dateutil_parser

from categorize import categorize

_TRAILING_PRICE_RE = re.compile(r"(-?\$?\d{1,4}\.\d{2})\s*[A-Za-z]?\s*$")
_QTY_AT_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*@\s*\$?(\d+(?:\.\d+)?)")
_WEIGHT_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:lb|lbs|kg|oz)\b\s*@?\s*\$?(\d+(?:\.\d+)?)?", re.IGNORECASE
)
_N_FOR_PRICE_RE = re.compile(r"(\d+)\s*(?:for|/)\s*\$?(\d+(?:\.\d+)?)", re.IGNORECASE)

_DATE_RE = re.compile(
    r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+\d{2,4})\b",
    re.IGNORECASE,
)

_NON_ITEM_PREFIXES = (
    "SUBTOTAL", "SUB TOTAL", "TOTAL", "TAX", "CASH", "CHANGE", "VISA",
    "DEBIT", "CREDIT", "MASTERCARD", "AMEX", "DISCOVER", "APPROVED",
    "AUTH", "REF", "ACCT", "ACCOUNT", "TERM", "MEMBER", "CASHIER",
    "REGISTER", "STORE #", "STORE NO", "THANK YOU", "BALANCE",
    "ITEMS SOLD", "ITEM COUNT", "EBT", "FSA", "HSA", "SAVINGS", "LOYALTY",
    "POINTS", "CHANGE DUE", "PHONE", "TEL:", "WWW.", "ORDER #",
    "TRANS", "SURVEY", "RECEIPT", "BARCODE", "CARD #",
)

_DISCOUNT_HINTS = ("COUPON", "DISCOUNT", "SAVINGS", "PROMO", "MANUF")


def _looks_like_non_item(line: str) -> bool:
    upper = line.strip().upper()
    if not upper:
        return True
    return any(upper.startswith(p) for p in _NON_ITEM_PREFIXES)


def _extract_date(lines):
    for line in lines:
        match = _DATE_RE.search(line)
        if not match:
            continue
        try:
            parsed = dateutil_parser.parse(match.group(1), fuzzy=False)
            # Reject implausible years (common OCR misreads).
            if 2000 <= parsed.year <= date.today().year + 1:
                return parsed.date()
        except (ValueError, OverflowError):
            continue
    return None


def _extract_store_name(lines):
    for line in lines[:5]:
        cleaned = line.strip()
        if len(cleaned) < 2:
            continue
        # Skip lines that are mostly digits/punctuation (addresses, phone).
        letters = sum(c.isalpha() for c in cleaned)
        if letters >= max(2, len(cleaned) * 0.4):
            return cleaned.title() if cleaned.isupper() else cleaned
    return "Unknown Store"


def _parse_amount_line(line):
    """Extract (amount,) from a SUBTOTAL/TAX/TOTAL-style summary line."""
    match = _TRAILING_PRICE_RE.search(line)
    if not match:
        return None
    try:
        return float(match.group(1).replace("$", ""))
    except ValueError:
        return None


def _parse_item_line(line):
    """Return a dict describing one purchased item, or None if the line
    doesn't look like an item at all."""
    match = _TRAILING_PRICE_RE.search(line)
    if not match:
        return None

    price_str = match.group(1).replace("$", "")
    try:
        total_price = float(price_str)
    except ValueError:
        return None

    name = line[: match.start()].strip(" -\t")
    if not name:
        return None

    quantity = 1.0
    unit_price = total_price

    qty_match = _QTY_AT_PRICE_RE.search(name)
    n_for_match = _N_FOR_PRICE_RE.search(name)
    weight_match = _WEIGHT_RE.search(name)

    if qty_match:
        quantity = float(qty_match.group(1))
        unit_price = float(qty_match.group(2))
        name = name[: qty_match.start()].strip(" -\t")
    elif n_for_match:
        quantity = float(n_for_match.group(1))
        bundle_price = float(n_for_match.group(2))
        unit_price = round(bundle_price / quantity, 2) if quantity else bundle_price
        name = name[: n_for_match.start()].strip(" -\t")
    elif weight_match:
        quantity = float(weight_match.group(1))
        if weight_match.group(2):
            unit_price = float(weight_match.group(2))
        else:
            unit_price = round(total_price / quantity, 2) if quantity else total_price
        name = name[: weight_match.start()].strip(" -\t")

    name = re.sub(r"\s{2,}", " ", name).strip()
    if not name:
        return None

    return {
        "name": name,
        "quantity": quantity,
        "unit_price": unit_price,
        "total_price": total_price,
    }


def parse_receipt_text(text: str) -> dict:
    raw_lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in raw_lines if ln.strip()]

    store_name = _extract_store_name(lines)
    purchase_date = _extract_date(lines)

    items = []
    subtotal = None
    tax = None
    total = None

    for line in lines:
        upper = line.strip().upper()

        if upper.startswith("SUBTOTAL") or upper.startswith("SUB TOTAL"):
            amt = _parse_amount_line(line)
            if amt is not None:
                subtotal = amt
            continue

        if upper.startswith("TOTAL") and not upper.startswith("SUBTOTAL"):
            amt = _parse_amount_line(line)
            if amt is not None:
                total = amt
            continue

        if upper.startswith("TAX"):
            amt = _parse_amount_line(line)
            if amt is not None:
                tax = amt
            continue

        if _looks_like_non_item(line):
            continue

        is_discount = any(hint in upper for hint in _DISCOUNT_HINTS)
        parsed = _parse_item_line(line)
        if parsed is None:
            continue

        if is_discount and items:
            # Apply as a reduction to the previous item rather than a
            # standalone line item.
            discount_amount = abs(parsed["total_price"])
            items[-1]["total_price"] = round(
                max(items[-1]["total_price"] - discount_amount, 0), 2
            )
            continue

        if parsed["total_price"] < 0:
            # Stray negative line with nothing to attach to; skip it.
            continue

        parsed["category"] = categorize(parsed["name"])
        items.append(parsed)

    if total is None and items:
        total = round(sum(i["total_price"] for i in items) + (tax or 0), 2)

    return {
        "store_name": store_name,
        "purchase_date": purchase_date,
        "items": items,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
    }
