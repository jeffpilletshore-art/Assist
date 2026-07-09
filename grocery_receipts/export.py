"""Export saved receipts for use outside this app.

Two audiences:
  - "Claude" exports: a flat CSV and a nested JSON dump with every field,
    meant to be uploaded to a Claude conversation for ad-hoc analysis.
  - "Simplifi" export: a CSV matching Quicken Simplifi's manual-import
    format (Date, Payee, Amount, Category, Tags, Notes, Check_No), so
    grocery spending shows up categorized in Simplifi too. Per Simplifi's
    own docs, CSV import supports one category per row and no true
    "splits" - so a receipt with five categorized items becomes five
    rows, which is also their recommended way to import split spending.
    Categories only land correctly if a category of the same name
    already exists in the user's Simplifi account; otherwise the row
    imports as "Uncategorized".
"""
import csv
import io
import json

from models import Receipt


def _csv_response_body(rows, header):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def _money(value):
    """Round a monetary float to cents, guarding against binary-float noise
    (e.g. summed floats landing on 24.759999999999998) leaking into exports."""
    return round(value, 2) if value is not None else None


def receipts_for_claude_csv():
    header = [
        "receipt_date", "store", "item", "category", "quantity",
        "unit_price", "item_total", "receipt_subtotal", "receipt_tax",
        "receipt_total",
    ]
    rows = []
    for receipt in Receipt.query.order_by(Receipt.purchase_date).all():
        for item in receipt.items:
            rows.append([
                receipt.purchase_date.isoformat() if receipt.purchase_date else "",
                receipt.store_name,
                item.name,
                item.category,
                item.quantity,
                _money(item.unit_price) if item.unit_price is not None else "",
                _money(item.total_price),
                _money(receipt.subtotal) if receipt.subtotal is not None else "",
                _money(receipt.tax) if receipt.tax is not None else "",
                _money(receipt.total) if receipt.total is not None else "",
            ])
    return _csv_response_body(rows, header)


def receipts_for_claude_json():
    receipts = []
    for receipt in Receipt.query.order_by(Receipt.purchase_date).all():
        receipts.append({
            "id": receipt.id,
            "store_name": receipt.store_name,
            "purchase_date": receipt.purchase_date.isoformat() if receipt.purchase_date else None,
            "subtotal": _money(receipt.subtotal),
            "tax": _money(receipt.tax),
            "total": _money(receipt.total),
            "items": [
                {
                    "name": item.name,
                    "category": item.category,
                    "quantity": item.quantity,
                    "unit_price": _money(item.unit_price),
                    "total_price": _money(item.total_price),
                }
                for item in receipt.items
            ],
        })
    return json.dumps({"receipts": receipts}, indent=2)


def _simplifi_date(d):
    # Simplifi requires M/D/YY with no zero-padding.
    return f"{d.month}/{d.day}/{d.strftime('%y')}"


def receipts_for_simplifi_csv(granularity="item"):
    header = ["Date", "Payee", "Amount", "Category", "Tags", "Notes", "Check_No"]
    rows = []
    receipts = Receipt.query.order_by(Receipt.purchase_date).all()

    if granularity == "item":
        for receipt in receipts:
            if not receipt.purchase_date:
                continue
            for item in receipt.items:
                rows.append([
                    _simplifi_date(receipt.purchase_date),
                    receipt.store_name,
                    f"-{item.total_price:.2f}",
                    item.category,
                    "Grocery Insights",
                    item.name,
                    "",
                ])
    else:  # one row per receipt, for users who don't want per-item splits
        for receipt in receipts:
            if not receipt.purchase_date:
                continue
            amount = receipt.total if receipt.total is not None else receipt.items_total
            rows.append([
                _simplifi_date(receipt.purchase_date),
                receipt.store_name,
                f"-{amount:.2f}",
                "Groceries",
                "Grocery Insights",
                f"{len(receipt.items)} items",
                "",
            ])

    return _csv_response_body(rows, header)
