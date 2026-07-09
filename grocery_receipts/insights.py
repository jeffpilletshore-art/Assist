"""Aggregation queries that turn stored receipts into spending insights."""
from collections import defaultdict
from datetime import date

from sqlalchemy import func

from models import Receipt, ReceiptItem, db


def summary_stats():
    receipt_count = db.session.query(func.count(Receipt.id)).scalar() or 0
    total_spent = db.session.query(func.sum(ReceiptItem.total_price)).scalar() or 0.0
    first_date = db.session.query(func.min(Receipt.purchase_date)).scalar()
    last_date = db.session.query(func.max(Receipt.purchase_date)).scalar()

    top_category_row = (
        db.session.query(ReceiptItem.category, func.sum(ReceiptItem.total_price).label("s"))
        .group_by(ReceiptItem.category)
        .order_by(func.sum(ReceiptItem.total_price).desc())
        .first()
    )

    return {
        "receipt_count": receipt_count,
        "total_spent": round(total_spent, 2),
        "avg_receipt": round(total_spent / receipt_count, 2) if receipt_count else 0.0,
        "first_date": first_date.isoformat() if first_date else None,
        "last_date": last_date.isoformat() if last_date else None,
        "top_category": top_category_row[0] if top_category_row else None,
    }


def monthly_spend(months=12):
    """Total spend per calendar month, most recent `months` months, oldest first."""
    rows = (
        db.session.query(
            func.strftime("%Y-%m", Receipt.purchase_date).label("month"),
            func.sum(ReceiptItem.total_price).label("total"),
        )
        .join(ReceiptItem, ReceiptItem.receipt_id == Receipt.id)
        .group_by("month")
        .order_by("month")
        .all()
    )
    data = [{"month": r.month, "total": round(r.total, 2)} for r in rows]
    return data[-months:]


def spend_by_category(start: date = None, end: date = None):
    query = db.session.query(
        ReceiptItem.category, func.sum(ReceiptItem.total_price).label("total")
    ).join(Receipt, Receipt.id == ReceiptItem.receipt_id)

    if start:
        query = query.filter(Receipt.purchase_date >= start)
    if end:
        query = query.filter(Receipt.purchase_date <= end)

    rows = query.group_by(ReceiptItem.category).order_by(func.sum(ReceiptItem.total_price).desc()).all()
    return [{"category": r.category, "total": round(r.total, 2)} for r in rows]


def spend_by_store():
    rows = (
        db.session.query(
            Receipt.store_name, func.sum(ReceiptItem.total_price).label("total")
        )
        .join(ReceiptItem, ReceiptItem.receipt_id == Receipt.id)
        .group_by(Receipt.store_name)
        .order_by(func.sum(ReceiptItem.total_price).desc())
        .all()
    )
    return [{"store": r.store_name, "total": round(r.total, 2)} for r in rows]


def top_items(limit=10, by="total"):
    """`by` is 'total' (spend) or 'count' (number of times purchased)."""
    order_col = func.sum(ReceiptItem.total_price) if by == "total" else func.count(ReceiptItem.id)
    rows = (
        db.session.query(
            ReceiptItem.name,
            func.sum(ReceiptItem.total_price).label("total"),
            func.count(ReceiptItem.id).label("times_purchased"),
        )
        .group_by(ReceiptItem.name)
        .order_by(order_col.desc())
        .limit(limit)
        .all()
    )
    return [
        {"name": r.name, "total": round(r.total, 2), "times_purchased": r.times_purchased}
        for r in rows
    ]


def item_price_history(item_name: str):
    rows = (
        db.session.query(
            Receipt.purchase_date, ReceiptItem.unit_price, Receipt.store_name
        )
        .join(Receipt, Receipt.id == ReceiptItem.receipt_id)
        .filter(func.lower(ReceiptItem.name) == item_name.lower())
        .order_by(Receipt.purchase_date)
        .all()
    )
    return [
        {
            "date": r.purchase_date.isoformat() if r.purchase_date else None,
            "unit_price": r.unit_price,
            "store": r.store_name,
        }
        for r in rows
    ]


def distinct_item_names(limit=200):
    rows = (
        db.session.query(ReceiptItem.name)
        .group_by(ReceiptItem.name)
        .order_by(func.count(ReceiptItem.id).desc())
        .limit(limit)
        .all()
    )
    return [r.name for r in rows]


def month_over_month_category_deltas():
    """Compare the two most recent calendar months of spend, per category."""
    rows = (
        db.session.query(
            func.strftime("%Y-%m", Receipt.purchase_date).label("month"),
            ReceiptItem.category,
            func.sum(ReceiptItem.total_price).label("total"),
        )
        .join(ReceiptItem, ReceiptItem.receipt_id == Receipt.id)
        .group_by("month", ReceiptItem.category)
        .order_by("month")
        .all()
    )

    by_month = defaultdict(dict)
    for r in rows:
        by_month[r.month][r.category] = r.total

    months = sorted(by_month.keys())
    if len(months) < 2:
        return []

    current, previous = months[-1], months[-2]
    categories = set(by_month[current]) | set(by_month[previous])
    deltas = []
    for category in categories:
        cur_val = by_month[current].get(category, 0.0)
        prev_val = by_month[previous].get(category, 0.0)
        change = cur_val - prev_val
        pct = (change / prev_val * 100) if prev_val else None
        deltas.append(
            {
                "category": category,
                "current": round(cur_val, 2),
                "previous": round(prev_val, 2),
                "change": round(change, 2),
                "pct_change": round(pct, 1) if pct is not None else None,
            }
        )
    deltas.sort(key=lambda d: abs(d["change"]), reverse=True)
    return deltas
