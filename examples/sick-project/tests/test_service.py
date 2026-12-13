from inventory.service import apply_discount, calculate_total, generate_inventory_report

ITEMS = [
    {"name": "Widget", "price": 2.5, "quantity": 4},
    {"name": "Gadget", "price": 10.0, "quantity": 1},
]


def test_calculate_total():
    assert calculate_total(ITEMS) == 20.0


def test_apply_discount():
    assert apply_discount(200, 10) == 180


def test_report_has_header():
    assert generate_inventory_report(ITEMS).startswith("INVENTORY REPORT")
