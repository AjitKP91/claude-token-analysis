"""Task: Find which file defines a specific function."""

from pathlib import Path

from tasks import BaseTask


class FindSymbolTask(BaseTask):
    @property
    def name(self) -> str:
        return "find_symbol"

    @property
    def description(self) -> str:
        return "Locate which file defines calculate_tax function"

    def setup(self, workdir: Path) -> None:
        # Create a multi-file codebase
        (workdir / "models.py").write_text('''\
from dataclasses import dataclass


@dataclass
class Product:
    name: str
    price: float
    category: str


@dataclass
class Order:
    products: list
    customer_id: str

    def subtotal(self):
        return sum(p.price for p in self.products)


def calculate_tax(order, tax_rate=0.08):
    """Calculate tax for an order based on subtotal and rate."""
    return round(order.subtotal() * tax_rate, 2)


def calculate_discount(order, discount_pct):
    """Apply percentage discount to order subtotal."""
    return round(order.subtotal() * (1 - discount_pct / 100), 2)
''')

        (workdir / "views.py").write_text('''\
from models import Order, Product, calculate_tax, calculate_discount


def format_receipt(order, tax_rate=0.08, discount_pct=0):
    subtotal = order.subtotal()
    tax = calculate_tax(order, tax_rate)
    discount = calculate_discount(order, discount_pct) if discount_pct else 0
    total = subtotal + tax - discount
    return f"Subtotal: ${subtotal:.2f}\\nTax: ${tax:.2f}\\nTotal: ${total:.2f}"


def list_products(products):
    return "\\n".join(f"- {p.name}: ${p.price:.2f}" for p in products)
''')

        (workdir / "utils.py").write_text('''\
import re


def validate_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def format_currency(amount):
    return f"${amount:,.2f}"


def slugify(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
''')

    def get_prompt(self) -> str:
        return (
            "Which file in this directory defines the calculate_tax function? "
            "Respond with ONLY the filename (e.g., 'models.py'), nothing else."
        )

    def validate(self, response: str, workdir: Path) -> bool:
        return "models.py" in response.lower()
