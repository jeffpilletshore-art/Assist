import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from parser import parse_receipt_text

BASIC_RECEIPT = """
TRADER JOE'S
123 Main St
Anytown, CA
01/15/2026

BANANAS                     1.99
ALMOND MILK                 3.49
BREAD WHOLE WHEAT           4.29
SUBTOTAL                    9.77
TAX                         0.78
TOTAL                      10.55
VISA ****1234
THANK YOU
"""

QTY_RECEIPT = """
SAFEWAY
456 Oak Ave
02/03/2026
CHICKEN BREAST 1.25 lb @ 3.99   4.99
BANANAS 2 @ 0.59                1.18
GALA APPLE 3 for 2.00           2.00
SUBTOTAL                        8.17
TAX                             0.65
TOTAL                           8.82
"""

DISCOUNT_RECEIPT = """
KROGER
03/10/2026
ORANGE JUICE                    4.99
COUPON                         -1.00
MILK                            3.29
SUBTOTAL                        7.28
TOTAL                           7.28
"""


def test_basic_receipt_store_and_date():
    parsed = parse_receipt_text(BASIC_RECEIPT)
    assert "Trader" in parsed["store_name"] or "TRADER" in parsed["store_name"].upper()
    assert parsed["purchase_date"] == date(2026, 1, 15)


def test_basic_receipt_items_and_totals():
    parsed = parse_receipt_text(BASIC_RECEIPT)
    names = [i["name"] for i in parsed["items"]]
    assert any("BANANAS" in n.upper() for n in names)
    assert any("ALMOND MILK" in n.upper() for n in names)
    assert any("BREAD" in n.upper() for n in names)
    assert parsed["subtotal"] == 9.77
    assert parsed["tax"] == 0.78
    assert parsed["total"] == 10.55
    # Metadata lines must not be treated as items.
    assert not any("VISA" in n.upper() for n in names)
    assert not any("THANK YOU" in n.upper() for n in names)


def test_quantity_and_weight_parsing():
    parsed = parse_receipt_text(QTY_RECEIPT)
    by_name = {i["name"].upper(): i for i in parsed["items"]}

    chicken = next(v for k, v in by_name.items() if "CHICKEN" in k)
    assert chicken["quantity"] == 1.25
    assert chicken["unit_price"] == 3.99
    assert chicken["total_price"] == 4.99

    bananas = next(v for k, v in by_name.items() if "BANANAS" in k)
    assert bananas["quantity"] == 2
    assert bananas["unit_price"] == 0.59
    assert bananas["total_price"] == 1.18

    apples = next(v for k, v in by_name.items() if "APPLE" in k)
    assert apples["quantity"] == 3
    assert apples["total_price"] == 2.00


def test_discount_applied_to_previous_item():
    parsed = parse_receipt_text(DISCOUNT_RECEIPT)
    names = [i["name"] for i in parsed["items"]]
    assert len(parsed["items"]) == 2  # coupon line should not become its own item
    oj = next(i for i in parsed["items"] if "ORANGE" in i["name"].upper())
    assert oj["total_price"] == 3.99  # 4.99 - 1.00 coupon


def test_items_are_categorized():
    parsed = parse_receipt_text(BASIC_RECEIPT)
    categories = {i["name"]: i["category"] for i in parsed["items"]}
    banana_item = next(v for k, v in categories.items() if "BANANAS" in k.upper())
    assert banana_item == "Produce"


def test_empty_text_returns_no_items():
    parsed = parse_receipt_text("")
    assert parsed["items"] == []
    assert parsed["total"] is None
