import os
import uuid
from datetime import date, datetime

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

import export as export_module
import insights
from categorize import CATEGORIES, categorize
from models import Receipt, ReceiptItem, db
from ocr import extract_text
from parser import parse_receipt_text

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "bmp", "tiff", "webp", "pdf"}

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(INSTANCE_DIR, exist_ok=True)


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(
        INSTANCE_DIR, "receipts.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB uploads

    db.init_app(app)
    with app.app_context():
        db.create_all()

    register_routes(app)
    return app


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def register_routes(app):
    @app.route("/")
    def dashboard():
        stats = insights.summary_stats()
        period = request.args.get("period", "month")
        if period not in ("month", "week"):
            period = "month"
        return render_template(
            "index.html",
            stats=stats,
            monthly=insights.monthly_spend(),
            categories=insights.spend_by_category(),
            stores=insights.spend_by_store(),
            top_items=insights.top_items(limit=10),
            deltas=insights.month_over_month_category_deltas(),
            item_names=insights.distinct_item_names(),
            text_insights=insights.generate_insights(),
            category_by_period=insights.spend_by_category_by_period(period=period),
            period=period,
        )

    @app.route("/uploads/<path:filename>")
    def uploaded_file(filename):
        return send_from_directory(UPLOAD_DIR, filename)

    @app.route("/upload", methods=["GET"])
    def upload_form():
        return render_template("upload.html")

    @app.route("/upload", methods=["POST"])
    def upload_receipt():
        file = request.files.get("receipt_file")
        if not file or file.filename == "":
            flash("Please choose a receipt image or PDF to upload.", "error")
            return redirect(url_for("upload_form"))

        if not _allowed_file(file.filename):
            flash("Unsupported file type. Please upload an image or PDF.", "error")
            return redirect(url_for("upload_form"))

        ext = file.filename.rsplit(".", 1)[1].lower()
        stored_name = f"{uuid.uuid4().hex}.{ext}"
        stored_path = os.path.join(UPLOAD_DIR, stored_name)
        file.save(stored_path)

        try:
            raw_text = extract_text(stored_path)
        except Exception as exc:
            flash(f"Couldn't read that file: {exc}", "error")
            return redirect(url_for("upload_form"))

        parsed = parse_receipt_text(raw_text)

        return render_template(
            "review.html",
            parsed=parsed,
            raw_text=raw_text,
            image_filename=stored_name,
            categories=CATEGORIES,
            today=date.today().isoformat(),
        )

    @app.route("/save", methods=["POST"])
    def save_receipt():
        form = request.form
        store_name = form.get("store_name", "Unknown Store").strip() or "Unknown Store"

        try:
            purchase_date = datetime.strptime(form.get("purchase_date"), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            purchase_date = date.today()

        def _float_or_none(value):
            try:
                return float(value)
            except (TypeError, ValueError):
                return None

        receipt = Receipt(
            store_name=store_name,
            purchase_date=purchase_date,
            subtotal=_float_or_none(form.get("subtotal")),
            tax=_float_or_none(form.get("tax")),
            total=_float_or_none(form.get("total")),
            image_filename=form.get("image_filename") or None,
            raw_text=form.get("raw_text") or None,
        )

        names = form.getlist("item_name[]")
        quantities = form.getlist("item_quantity[]")
        unit_prices = form.getlist("item_unit_price[]")
        total_prices = form.getlist("item_total_price[]")
        item_categories = form.getlist("item_category[]")

        for i, name in enumerate(names):
            if not name.strip():
                continue
            quantity = _float_or_none(quantities[i]) if i < len(quantities) else 1.0
            unit_price = _float_or_none(unit_prices[i]) if i < len(unit_prices) else None
            total_price = _float_or_none(total_prices[i]) if i < len(total_prices) else None
            category = (
                item_categories[i]
                if i < len(item_categories) and item_categories[i]
                else categorize(name)
            )
            receipt.items.append(
                ReceiptItem(
                    name=name.strip(),
                    category=category,
                    quantity=quantity if quantity is not None else 1.0,
                    unit_price=unit_price,
                    total_price=total_price if total_price is not None else 0.0,
                )
            )

        db.session.add(receipt)
        db.session.commit()
        flash("Receipt saved.", "success")
        return redirect(url_for("receipt_detail", receipt_id=receipt.id))

    @app.route("/receipts")
    def receipts_list():
        receipts = Receipt.query.order_by(Receipt.purchase_date.desc()).all()
        return render_template("receipts_list.html", receipts=receipts)

    @app.route("/receipts/<int:receipt_id>")
    def receipt_detail(receipt_id):
        receipt = Receipt.query.get_or_404(receipt_id)
        return render_template("receipt_detail.html", receipt=receipt)

    @app.route("/receipts/<int:receipt_id>/delete", methods=["POST"])
    def delete_receipt(receipt_id):
        receipt = Receipt.query.get_or_404(receipt_id)
        if receipt.image_filename:
            image_path = os.path.join(UPLOAD_DIR, receipt.image_filename)
            if os.path.exists(image_path):
                os.remove(image_path)
        db.session.delete(receipt)
        db.session.commit()
        flash("Receipt deleted.", "success")
        return redirect(url_for("receipts_list"))

    @app.route("/export")
    def export_page():
        return render_template("export.html")

    @app.route("/export/claude.csv")
    def export_claude_csv():
        body = export_module.receipts_for_claude_csv()
        return Response(
            body,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=grocery-insights-export.csv"},
        )

    @app.route("/export/claude.json")
    def export_claude_json():
        body = export_module.receipts_for_claude_json()
        return Response(
            body,
            mimetype="application/json",
            headers={"Content-Disposition": "attachment; filename=grocery-insights-export.json"},
        )

    @app.route("/export/simplifi.csv")
    def export_simplifi_csv():
        granularity = request.args.get("granularity", "item")
        if granularity not in ("item", "receipt"):
            granularity = "item"
        body = export_module.receipts_for_simplifi_csv(granularity=granularity)
        filename = f"simplifi-import-{granularity}.csv"
        return Response(
            body,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.route("/api/item-history")
    def api_item_history():
        item_name = request.args.get("name", "")
        if not item_name:
            return jsonify([])
        return jsonify(insights.item_price_history(item_name))


app = create_app()

if __name__ == "__main__":
    # Binds to localhost only: this dev server (and its interactive
    # debugger) should not be exposed on the network.
    app.run(debug=True, host="127.0.0.1", port=5050)
