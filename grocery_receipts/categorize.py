"""Keyword-based grocery item categorizer.

OCR'd receipts rarely include a category, so we infer one from the item
name using a keyword lookup. This is a heuristic, not a guarantee — the
UI always lets a user override the category for any line item.
"""
import re

CATEGORIES = [
    "Produce",
    "Dairy & Eggs",
    "Meat & Seafood",
    "Bakery",
    "Frozen",
    "Pantry",
    "Beverages",
    "Snacks",
    "Household",
    "Personal Care",
    "Alcohol",
    "Other",
]

# Ordered so more specific keywords are checked before generic ones.
_KEYWORDS = {
    "Produce": [
        "apple", "banana", "orange", "grape", "lettuce", "spinach", "kale",
        "tomato", "onion", "potato", "carrot", "avocado", "pepper", "cucumber",
        "broccoli", "cauliflower", "mushroom", "berry", "berries", "lemon",
        "lime", "garlic", "celery", "squash", "zucchini", "melon", "mango",
        "peach", "pear", "plum", "cilantro", "herb", "produce", "salad kit",
        "sweet potato", "corn",
    ],
    "Dairy & Eggs": [
        "milk", "cheese", "yogurt", "yoghurt", "butter", "egg", "cream",
        "half & half", "half and half", "sour cream", "cottage cheese",
        "cheddar", "mozzarella", "parmesan",
    ],
    "Meat & Seafood": [
        "chicken", "beef", "pork", "turkey", "bacon", "sausage", "ham",
        "steak", "ground beef", "salmon", "shrimp", "fish", "tilapia",
        "tuna", "meatball", "hot dog", "ribs", "lamb", "deli meat",
    ],
    "Bakery": [
        "bread", "bagel", "muffin", "croissant", "roll", "bun", "cake",
        "donut", "doughnut", "tortilla", "pastry", "pie", "baguette",
    ],
    "Frozen": [
        "frozen", "ice cream", "pizza", "waffle", "popsicle", "gelato",
        "frzn",
    ],
    "Beverages": [
        "water", "soda", "juice", "coffee", "tea", "cola", "sparkling",
        "gatorade", "energy drink", "kombucha", "lemonade", "milk alt",
        "almond milk", "oat milk", "soy milk",
    ],
    "Snacks": [
        "chip", "cracker", "cookie", "candy", "chocolate", "popcorn",
        "pretzel", "granola", "nuts", "trail mix", "snack bar", "jerky",
    ],
    "Alcohol": [
        "beer", "wine", "vodka", "whiskey", "whisky", "rum", "tequila",
        "gin", "cider", "champagne", "seltzer hard", "ipa", "lager",
    ],
    "Household": [
        "paper towel", "toilet paper", "detergent", "dish soap", "trash bag",
        "foil", "plastic wrap", "cleaner", "bleach", "sponge", "batteries",
        "light bulb", "laundry", "napkin", "ziploc", "storage bag",
    ],
    "Personal Care": [
        "shampoo", "conditioner", "soap", "toothpaste", "toothbrush",
        "deodorant", "lotion", "razor", "tissue", "vitamin", "medicine",
        "bandage", "sunscreen", "makeup",
    ],
    "Pantry": [
        "rice", "pasta", "flour", "sugar", "salt", "oil", "sauce", "soup",
        "cereal", "oats", "oatmeal", "bean", "canned", "spice", "honey",
        "syrup", "peanut butter", "jam", "jelly", "broth", "stock",
        "vinegar", "ketchup", "mustard", "mayo", "mayonnaise", "dressing",
        "salsa", "tortilla chip",
    ],
}

_COMPILED = {
    category: [re.compile(r"\b" + re.escape(kw) + r"(?:e?s)?\b", re.IGNORECASE) for kw in kws]
    for category, kws in _KEYWORDS.items()
}


def categorize(item_name: str) -> str:
    """Return the best-guess category for a raw item name string."""
    if not item_name:
        return "Other"
    name = item_name.lower()
    for category, patterns in _COMPILED.items():
        for pattern in patterns:
            if pattern.search(name):
                return category
    return "Other"
