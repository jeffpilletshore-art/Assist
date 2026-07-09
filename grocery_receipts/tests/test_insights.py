import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import insights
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
        yield app


def _add_receipt(store, day, items):
    receipt = Receipt(store_name=store, purchase_date=day, total=sum(p for _, _, p in items))
    for name, category, price in items:
        receipt.items.append(
            ReceiptItem(name=name, category=category, quantity=1, unit_price=price, total_price=price)
        )
    db.session.add(receipt)
    db.session.commit()
    return receipt


def test_summary_stats(app):
    with app.app_context():
        _add_receipt("Trader Joe's", date(2026, 1, 5), [("Bananas", "Produce", 2.0)])
        _add_receipt("Safeway", date(2026, 2, 5), [("Milk", "Dairy & Eggs", 3.0)])

        stats = insights.summary_stats()
        assert stats["receipt_count"] == 2
        assert stats["total_spent"] == 5.0
        assert stats["avg_receipt"] == 2.5


def test_monthly_spend(app):
    with app.app_context():
        _add_receipt("Store A", date(2026, 1, 5), [("Item1", "Other", 10.0)])
        _add_receipt("Store A", date(2026, 1, 20), [("Item2", "Other", 5.0)])
        _add_receipt("Store A", date(2026, 2, 3), [("Item3", "Other", 7.0)])

        result = insights.monthly_spend()
        by_month = {r["month"]: r["total"] for r in result}
        assert by_month["2026-01"] == 15.0
        assert by_month["2026-02"] == 7.0


def test_spend_by_category(app):
    with app.app_context():
        _add_receipt(
            "Store A",
            date(2026, 1, 5),
            [("Bananas", "Produce", 2.0), ("Milk", "Dairy & Eggs", 3.0), ("Apples", "Produce", 4.0)],
        )
        result = {r["category"]: r["total"] for r in insights.spend_by_category()}
        assert result["Produce"] == 6.0
        assert result["Dairy & Eggs"] == 3.0


def test_item_price_history(app):
    with app.app_context():
        _add_receipt("Store A", date(2026, 1, 1), [("Eggs", "Dairy & Eggs", 3.5)])
        _add_receipt("Store A", date(2026, 2, 1), [("Eggs", "Dairy & Eggs", 4.25)])

        history = insights.item_price_history("Eggs")
        assert [h["unit_price"] for h in history] == [3.5, 4.25]


def test_month_over_month_deltas(app):
    with app.app_context():
        _add_receipt("Store A", date(2026, 1, 1), [("Bananas", "Produce", 5.0)])
        _add_receipt("Store A", date(2026, 2, 1), [("Bananas", "Produce", 8.0)])

        deltas = insights.month_over_month_category_deltas()
        produce = next(d for d in deltas if d["category"] == "Produce")
        assert produce["current"] == 8.0
        assert produce["previous"] == 5.0
        assert produce["change"] == 3.0


def test_weekly_spend(app):
    with app.app_context():
        _add_receipt("Store A", date(2026, 1, 5), [("Item1", "Other", 10.0)])
        _add_receipt("Store A", date(2026, 1, 6), [("Item2", "Other", 5.0)])
        _add_receipt("Store A", date(2026, 1, 20), [("Item3", "Other", 7.0)])

        result = insights.weekly_spend()
        assert len(result) == 2
        assert sum(w["total"] for w in result) == 22.0


def test_spend_by_category_by_period_month(app):
    with app.app_context():
        _add_receipt(
            "Store A", date(2026, 1, 5),
            [("Bananas", "Produce", 5.0), ("Milk", "Dairy & Eggs", 3.0)],
        )
        _add_receipt("Store A", date(2026, 2, 5), [("Bananas", "Produce", 8.0)])

        result = insights.spend_by_category_by_period(period="month")
        assert result["periods"] == ["2026-01", "2026-02"]
        assert "Produce" in result["categories"]
        produce_idx = result["categories"].index("Produce")
        assert result["categories"][0] == "Produce"  # ranked by total spend, Produce highest
        assert result["matrix"]["Produce"] == [5.0, 8.0]
        assert result["matrix"]["Dairy & Eggs"] == [3.0, 0.0]


def test_generate_insights_smoke(app):
    with app.app_context():
        assert insights.generate_insights() == []  # no data yet

        _add_receipt("Trader Joe's", date(2026, 1, 5), [("Bananas", "Produce", 5.0)])
        _add_receipt("Safeway", date(2026, 2, 5), [("Bananas", "Produce", 12.0)])

        result = insights.generate_insights()
        assert len(result) > 0
        assert all(isinstance(line, str) for line in result)
