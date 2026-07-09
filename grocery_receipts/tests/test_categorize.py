import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from categorize import categorize


def test_produce():
    assert categorize("ORGANIC BANANAS") == "Produce"
    assert categorize("Roma Tomatoes") == "Produce"


def test_dairy():
    assert categorize("2% MILK GAL") == "Dairy & Eggs"
    assert categorize("Large Eggs 12ct") == "Dairy & Eggs"


def test_meat():
    assert categorize("BONELESS CHICKEN BREAST") == "Meat & Seafood"


def test_household():
    assert categorize("BOUNTY PAPER TOWEL") == "Household"


def test_unknown_falls_back_to_other():
    assert categorize("XYZQWERTY123") == "Other"


def test_empty_string():
    assert categorize("") == "Other"
