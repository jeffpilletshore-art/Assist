import csv
import io
import json
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import export as export_module
from models import Receipt, ReceiptItem, db


@pytest.fixture
def app():
    from flask import Flask

    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    with app.app_context():
        db.create_all()

        receipt = Receipt(
            store_name="Trader Joe's",
            purchase_date=date(2026, 3, 4),
            subtotal=9.98,
            tax=0.80,
            total=10.78,
        )
        receipt.items.append(
            ReceiptItem(name="Bananas", category="Produce", quantity=1, unit_price=1.99, total_price=1.99)
        )
        receipt.items.append(
            ReceiptItem(name="Milk", category="Dairy & Eggs", quantity=1, unit_price=7.99, total_price=7.99)
        )
        db.session.add(receipt)
        db.session.commit()

        yield app


def test_claude_csv_has_one_row_per_item(app):
    with app.app_context():
        body = export_module.receipts_for_claude_csv()
        rows = list(csv.reader(io.StringIO(body)))
        header, data_rows = rows[0], rows[1:]
        assert header == [
            "receipt_date", "store", "item", "category", "quantity",
            "unit_price", "item_total", "receipt_subtotal", "receipt_tax",
            "receipt_total",
        ]
        assert len(data_rows) == 2
        names = {r[2] for r in data_rows}
        assert names == {"Bananas", "Milk"}


def test_claude_json_structure(app):
    with app.app_context():
        body = export_module.receipts_for_claude_json()
        data = json.loads(body)
        assert len(data["receipts"]) == 1
        receipt = data["receipts"][0]
        assert receipt["store_name"] == "Trader Joe's"
        assert receipt["purchase_date"] == "2026-03-04"
        assert len(receipt["items"]) == 2


def test_simplifi_csv_per_item_format(app):
    with app.app_context():
        body = export_module.receipts_for_simplifi_csv(granularity="item")
        rows = list(csv.reader(io.StringIO(body)))
        header, data_rows = rows[0], rows[1:]

        # Exact header Simplifi's CSV importer expects.
        assert header == ["Date", "Payee", "Amount", "Category", "Tags", "Notes", "Check_No"]
        assert len(data_rows) == 2

        by_notes = {r[5]: r for r in data_rows}
        bananas_row = by_notes["Bananas"]
        assert bananas_row[0] == "3/4/26"  # M/D/YY, no zero-padding
        assert bananas_row[1] == "Trader Joe's"
        assert bananas_row[2] == "-1.99"  # expenses are negative
        assert bananas_row[3] == "Produce"


def test_simplifi_csv_per_receipt_format(app):
    with app.app_context():
        body = export_module.receipts_for_simplifi_csv(granularity="receipt")
        rows = list(csv.reader(io.StringIO(body)))
        header, data_rows = rows[0], rows[1:]
        assert header == ["Date", "Payee", "Amount", "Category", "Tags", "Notes", "Check_No"]
        assert len(data_rows) == 1
        row = data_rows[0]
        assert row[2] == "-10.78"  # full receipt total, negative
        assert row[3] == "Groceries"
