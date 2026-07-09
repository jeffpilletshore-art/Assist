# Grocery Insights

A small web app that scans grocery receipts (photo or PDF) and turns them
into spending insights: monthly trends, category breakdowns, top items,
and per-item price history across stores.

## How it works

1. **Upload** a photo or PDF of a receipt.
2. **OCR** (Tesseract, via `pytesseract`) reads the text off the image.
   Digital PDFs try a direct text extraction first (`pdfminer.six`) and
   only fall back to OCR if that comes back empty.
3. A **heuristic parser** (`parser.py`) turns the raw OCR text into a
   store name, date, line items (name/quantity/unit price/total), and a
   subtotal/tax/total, and guesses a category for each item
   (`categorize.py`) from a keyword list.
4. You **review and correct** the parsed result in a form before it's
   saved — OCR and receipt formats are messy, so this step matters.
5. The **dashboard** (`insights.py` + Chart.js) aggregates everything
   you've saved into monthly spend trends, category/store breakdowns,
   top items, month-over-month category deltas, and a price-history
   lookup for any item you've bought more than once.

## Running it

Requires the Tesseract OCR engine and Poppler (for PDF rendering) as
system packages, in addition to the Python dependencies:

```bash
# Debian/Ubuntu
sudo apt-get install tesseract-ocr poppler-utils

pip install -r requirements.txt
python app.py
```

Then open http://localhost:5050.

Data is stored in a local SQLite database (`instance/receipts.db`), and
uploaded receipt images are kept in `uploads/` so you can revisit them
from the receipt detail page.

## Project layout

```
app.py            Flask routes: upload, review/edit, save, dashboard, receipts
models.py         SQLAlchemy models (Receipt, ReceiptItem)
ocr.py            Image/PDF -> raw text (Tesseract / pdfminer / pdf2image)
parser.py         Raw text -> structured receipt (store, date, items, totals)
categorize.py     Keyword-based item categorizer
insights.py        Aggregation queries that power the dashboard
templates/        Jinja templates
static/           CSS + vendored Chart.js (no CDN dependency)
tests/            Unit tests for the parser, categorizer, and insights queries
```

## Notes on accuracy

Receipt layouts vary a lot by store, and OCR is never perfect. The
parser is a best-effort heuristic (regex-based line matching for
prices, quantities, weights, and discounts) rather than a guarantee —
that's why every scan goes through an editable review step before
anything is saved. If you find a receipt format it handles badly, the
raw OCR text is shown on the review page to help debug why.
