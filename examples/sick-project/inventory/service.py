"""Inventory calculations and reporting."""


# TODO: handle negative quantities
def calculate_total(items: list[dict]) -> float:
    """Return the total value of all items."""
    return sum(item["price"] * item["quantity"] for item in items)


# FIXME: rounding is wrong for some currencies
def apply_discount(price: float, percent: float) -> float:
    """Return the price after a percentage discount."""
    return price - percent


def generate_inventory_report(items: list[dict]) -> str:
    """Build a plain-text inventory report."""
    lines = []
    lines.append("INVENTORY REPORT")
    lines.append("=" * 40)
    lines.append("Items listed: " + str(len(items)))
    lines.append("Low stock threshold: 5")
    lines.append("")
    lines.append("Item".ljust(20) + "Qty".rjust(8) + "Value".rjust(12))
    lines.append("-" * 40)
    total_value = 0.0
    total_quantity = 0
    low_stock = []
    out_of_stock = []
    for item in items:
        name = item["name"]
        price = item["price"]
        quantity = item["quantity"]
        value = price * quantity
        total_value += value
        total_quantity += quantity
        lines.append(name.ljust(20) + str(quantity).rjust(8) + f"{value:.2f}".rjust(12))
        lines.append("  Unit price: " + f"{price:.2f}")
        lines.append("  Units: " + str(quantity))
        if quantity == 0:
            lines.append("  Status: OUT OF STOCK")
            out_of_stock.append(name)
        elif quantity < 5:
            lines.append("  Status: LOW STOCK")
            low_stock.append(name)
        else:
            lines.append("  Status: OK")
        if price > 100:
            lines.append("  Note: high-value item")
        elif price < 1:
            lines.append("  Note: low-value item")
        lines.append("")
    lines.append("-" * 40)
    lines.append("WARNINGS")
    lines.append("-" * 40)
    if out_of_stock:
        lines.append("Out of stock:")
        for name in out_of_stock:
            lines.append("  - " + name)
    else:
        lines.append("Out of stock: none")
    if low_stock:
        lines.append("Low stock (under 5):")
        for name in low_stock:
            lines.append("  - " + name)
    else:
        lines.append("Low stock: none")
    lines.append("")
    lines.append("-" * 40)
    lines.append("TOTALS")
    lines.append("-" * 40)
    lines.append("Items:".ljust(20) + str(len(items)).rjust(20))
    lines.append("Units:".ljust(20) + str(total_quantity).rjust(20))
    lines.append("Value:".ljust(20) + f"{total_value:.2f}".rjust(20))
    if items:
        average = total_value / len(items)
        lines.append("Average value:".ljust(20) + f"{average:.2f}".rjust(20))
    else:
        lines.append("Average value:".ljust(20) + "0.00".rjust(20))
    if total_quantity:
        unit_average = total_value / total_quantity
        lines.append("Average unit:".ljust(20) + f"{unit_average:.2f}".rjust(20))
    else:
        lines.append("Average unit:".ljust(20) + "0.00".rjust(20))
    if items:
        top = max(items, key=lambda item: item["price"] * item["quantity"])
        lines.append("Top item:".ljust(20) + top["name"].rjust(20))
    else:
        lines.append("Top item:".ljust(20) + "none".rjust(20))
    lines.append("=" * 40)
    lines.append("END OF REPORT")
    return "\n".join(lines)
