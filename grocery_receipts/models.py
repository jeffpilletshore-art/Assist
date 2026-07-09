from datetime import datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Receipt(db.Model):
    __tablename__ = "receipts"

    id = db.Column(db.Integer, primary_key=True)
    store_name = db.Column(db.String(200), nullable=False, default="Unknown Store")
    purchase_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    subtotal = db.Column(db.Float, nullable=True)
    tax = db.Column(db.Float, nullable=True)
    total = db.Column(db.Float, nullable=True)
    image_filename = db.Column(db.String(300), nullable=True)
    raw_text = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship(
        "ReceiptItem", backref="receipt", cascade="all, delete-orphan", lazy=True
    )

    @property
    def items_total(self):
        return round(sum(item.total_price or 0 for item in self.items), 2)

    def to_dict(self):
        return {
            "id": self.id,
            "store_name": self.store_name,
            "purchase_date": self.purchase_date.isoformat() if self.purchase_date else None,
            "subtotal": self.subtotal,
            "tax": self.tax,
            "total": self.total,
            "items_total": self.items_total,
            "item_count": len(self.items),
        }


class ReceiptItem(db.Model):
    __tablename__ = "receipt_items"

    id = db.Column(db.Integer, primary_key=True)
    receipt_id = db.Column(db.Integer, db.ForeignKey("receipts.id"), nullable=False)
    name = db.Column(db.String(300), nullable=False)
    category = db.Column(db.String(100), nullable=False, default="Other")
    quantity = db.Column(db.Float, nullable=False, default=1.0)
    unit_price = db.Column(db.Float, nullable=True)
    total_price = db.Column(db.Float, nullable=False, default=0.0)

    def to_dict(self):
        return {
            "id": self.id,
            "receipt_id": self.receipt_id,
            "name": self.name,
            "category": self.category,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "total_price": self.total_price,
        }
