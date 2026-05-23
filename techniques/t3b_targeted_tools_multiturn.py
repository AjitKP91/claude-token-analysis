"""Technique 3b: Targeted Tool Usage — Multi-Turn benchmark.

Unlike T3 (one-shot), this uses --resume to chain multiple prompts into one session.
Claude must EXPLORE a large codebase across turns, making targeted reads measurably valuable.
"""

import tempfile
import uuid
import json
from pathlib import Path

from metrics import ConditionMetrics, TechniqueResult
from runner import ClaudeRunner


# 20-file Python project where the bug is buried deep
def _create_large_codebase(workdir: Path) -> None:
    """Create a realistic multi-file project with a buried bug."""

    # Main app structure
    (workdir / "app").mkdir()
    (workdir / "app" / "__init__.py").write_text("")
    (workdir / "app" / "main.py").write_text('''\
from app.routes import register_routes
from app.database import init_db
from app.config import load_settings


def create_app():
    settings = load_settings()
    db = init_db(settings["database_url"])
    app = {"settings": settings, "db": db, "routes": []}
    register_routes(app)
    return app


if __name__ == "__main__":
    app = create_app()
    print(f"App running with {len(app['routes'])} routes")
''')

    (workdir / "app" / "config.py").write_text('''\
import os
import json
from pathlib import Path


DEFAULT_CONFIG = {
    "database_url": "sqlite:///app.db",
    "debug": False,
    "port": 8080,
    "max_connections": 100,
    "log_level": "INFO",
}


def load_settings(config_path: str = "config.json") -> dict:
    settings = DEFAULT_CONFIG.copy()
    path = Path(config_path)
    if path.exists():
        with open(path) as f:
            overrides = json.load(f)
        settings.update(overrides)
    # Environment overrides
    for key in settings:
        env_val = os.environ.get(f"APP_{key.upper()}")
        if env_val:
            settings[key] = env_val
    return settings
''')

    (workdir / "app" / "database.py").write_text('''\
import sqlite3
from contextlib import contextmanager


class Database:
    def __init__(self, url: str):
        self.url = url
        self._conn = None

    def connect(self):
        db_path = self.url.replace("sqlite:///", "")
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        return self._conn

    @contextmanager
    def transaction(self):
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def execute(self, query: str, params=None):
        conn = self.connect()
        cursor = conn.cursor()
        cursor.execute(query, params or [])
        return cursor.fetchall()


def init_db(url: str) -> Database:
    db = Database(url)
    db.connect()
    return db
''')

    (workdir / "app" / "routes.py").write_text('''\
from app.handlers import user_handler, product_handler, order_handler


def register_routes(app):
    routes = [
        ("GET", "/users", user_handler.list_users),
        ("GET", "/users/:id", user_handler.get_user),
        ("POST", "/users", user_handler.create_user),
        ("GET", "/products", product_handler.list_products),
        ("POST", "/orders", order_handler.create_order),
        ("GET", "/orders/:id", order_handler.get_order),
    ]
    app["routes"] = routes
    return routes
''')

    (workdir / "app" / "handlers").mkdir()
    (workdir / "app" / "handlers" / "__init__.py").write_text("")

    (workdir / "app" / "handlers" / "user_handler.py").write_text('''\
from app.models import User
from app.services.user_service import UserService


def list_users(app, request):
    service = UserService(app["db"])
    users = service.get_all()
    return {"users": [u.to_dict() for u in users]}


def get_user(app, request):
    user_id = request["params"]["id"]
    service = UserService(app["db"])
    user = service.get_by_id(user_id)
    if not user:
        return {"error": "Not found"}, 404
    return user.to_dict()


def create_user(app, request):
    data = request["body"]
    service = UserService(app["db"])
    user = service.create(data["name"], data["email"])
    return user.to_dict(), 201
''')

    (workdir / "app" / "handlers" / "product_handler.py").write_text('''\
from app.models import Product
from app.services.product_service import ProductService


def list_products(app, request):
    service = ProductService(app["db"])
    products = service.get_all()
    return {"products": [p.to_dict() for p in products]}
''')

    (workdir / "app" / "handlers" / "order_handler.py").write_text('''\
from app.models import Order
from app.services.order_service import OrderService


def create_order(app, request):
    data = request["body"]
    service = OrderService(app["db"])
    order = service.create(data["user_id"], data["items"])
    return order.to_dict(), 201


def get_order(app, request):
    order_id = request["params"]["id"]
    service = OrderService(app["db"])
    order = service.get_by_id(order_id)
    if not order:
        return {"error": "Not found"}, 404
    return order.to_dict()
''')

    (workdir / "app" / "models.py").write_text('''\
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class User:
    id: int
    name: str
    email: str
    created_at: Optional[datetime] = None

    def to_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email}


@dataclass
class Product:
    id: int
    name: str
    price: float
    stock: int = 0

    def to_dict(self):
        return {"id": self.id, "name": self.name, "price": self.price, "stock": self.stock}


@dataclass
class OrderItem:
    product_id: int
    quantity: int
    price: float


@dataclass
class Order:
    id: int
    user_id: int
    items: list = field(default_factory=list)
    status: str = "pending"

    @property
    def total(self):
        return sum(item.price * item.quantity for item in self.items)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "total": self.total,
            "status": self.status,
            "items": [{"product_id": i.product_id, "qty": i.quantity} for i in self.items],
        }
''')

    (workdir / "app" / "services").mkdir()
    (workdir / "app" / "services" / "__init__.py").write_text("")

    (workdir / "app" / "services" / "user_service.py").write_text('''\
from app.models import User


class UserService:
    def __init__(self, db):
        self.db = db

    def get_all(self):
        rows = self.db.execute("SELECT id, name, email FROM users")
        return [User(id=r[0], name=r[1], email=r[2]) for r in rows]

    def get_by_id(self, user_id: int):
        rows = self.db.execute("SELECT id, name, email FROM users WHERE id = ?", [user_id])
        if not rows:
            return None
        r = rows[0]
        return User(id=r[0], name=r[1], email=r[2])

    def create(self, name: str, email: str):
        self.db.execute("INSERT INTO users (name, email) VALUES (?, ?)", [name, email])
        rows = self.db.execute("SELECT last_insert_rowid()")
        return User(id=rows[0][0], name=name, email=email)
''')

    (workdir / "app" / "services" / "product_service.py").write_text('''\
from app.models import Product


class ProductService:
    def __init__(self, db):
        self.db = db

    def get_all(self):
        rows = self.db.execute("SELECT id, name, price, stock FROM products")
        return [Product(id=r[0], name=r[1], price=r[2], stock=r[3]) for r in rows]

    def get_by_id(self, product_id: int):
        rows = self.db.execute(
            "SELECT id, name, price, stock FROM products WHERE id = ?", [product_id]
        )
        if not rows:
            return None
        r = rows[0]
        return Product(id=r[0], name=r[1], price=r[2], stock=r[3])
''')

    # THE BUG IS HERE — order_service.py has an off-by-one in stock validation
    (workdir / "app" / "services" / "order_service.py").write_text('''\
from app.models import Order, OrderItem
from app.services.product_service import ProductService


class OrderService:
    def __init__(self, db):
        self.db = db
        self.product_service = ProductService(db)

    def create(self, user_id: int, items_data: list) -> Order:
        """Create a new order after validating stock."""
        order_items = []
        for item in items_data:
            product = self.product_service.get_by_id(item["product_id"])
            if not product:
                raise ValueError(f"Product {item['product_id']} not found")

            # BUG: should be >= not > (allows ordering exactly 0 stock)
            if product.stock > item["quantity"]:
                raise ValueError(
                    f"Insufficient stock for {product.name}: "
                    f"requested {item['quantity']}, available {product.stock}"
                )

            order_items.append(OrderItem(
                product_id=product.id,
                quantity=item["quantity"],
                price=product.price,
            ))

        # Insert order
        self.db.execute(
            "INSERT INTO orders (user_id, status) VALUES (?, ?)",
            [user_id, "pending"]
        )
        rows = self.db.execute("SELECT last_insert_rowid()")
        order_id = rows[0][0]

        for oi in order_items:
            self.db.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                [order_id, oi.product_id, oi.quantity, oi.price]
            )

        return Order(id=order_id, user_id=user_id, items=order_items)

    def get_by_id(self, order_id: int):
        rows = self.db.execute("SELECT id, user_id, status FROM orders WHERE id = ?", [order_id])
        if not rows:
            return None
        r = rows[0]
        item_rows = self.db.execute(
            "SELECT product_id, quantity, price FROM order_items WHERE order_id = ?",
            [order_id]
        )
        items = [OrderItem(product_id=ir[0], quantity=ir[1], price=ir[2]) for ir in item_rows]
        return Order(id=r[0], user_id=r[1], items=items, status=r[2])
''')

    # Test file that reveals the bug
    (workdir / "tests").mkdir()
    (workdir / "tests" / "__init__.py").write_text("")
    (workdir / "tests" / "test_order_service.py").write_text('''\
"""Tests for OrderService — one test currently fails due to stock validation bug."""


def test_order_rejects_when_insufficient_stock():
    """
    When product stock is 5 and we order 10, it should raise ValueError.
    BUG: Currently this passes INCORRECTLY because the comparison is inverted.
    The condition `stock > quantity` raises when stock IS sufficient.
    It should be `stock < quantity` or `quantity > stock`.
    """
    # This test documents the expected behavior:
    # ordering more than stock should fail
    # ordering equal to or less than stock should succeed
    pass


def test_order_succeeds_with_sufficient_stock():
    """When product stock is 10 and we order 5, it should succeed."""
    pass
''')


TARGETED_CLAUDEMD = """\
# Project

Python web app. When exploring code to find bugs:
1. Use grep/search to locate relevant files first
2. Read only the specific lines you need (use offset/limit)
3. Don't read entire files — focus on the function containing the issue
"""

NO_INSTRUCTION_CLAUDEMD = """\
# Project

Python web app.
"""


def run_targeted_tools_multiturn_benchmark(
    tasks: list,  # unused — this technique uses its own custom task
    runner: ClaudeRunner,
    repeats: int,
    workdir,
) -> TechniqueResult:
    """Multi-turn benchmark: Claude explores a large codebase to find and fix a bug."""

    baseline = ConditionMetrics(label="no targeting instruction (multi-turn)")
    optimized = ConditionMetrics(label="with targeting instruction (multi-turn)")
    task_results = {}

    prompts = [
        (
            "This project has a bug in the order creation flow. "
            "The stock validation logic is inverted — it rejects orders when stock IS sufficient "
            "and allows orders when stock is INSUFFICIENT. "
            "Find which file has this bug. Tell me the filename and line number."
        ),
        (
            "Now fix the bug you found. Show me the corrected code for that function."
        ),
    ]

    def validate_found_bug(response: str) -> bool:
        text = response.lower()
        return "order_service" in text and ("stock" in text or "quantity" in text)

    def validate_fixed_bug(response: str) -> bool:
        text = response.lower().replace(" ", "")
        # The fix should change `stock > quantity` to `stock < quantity` or `quantity > stock`
        fix_patterns = ["stock<", "quantity>stock", "<item", ">=", "notenough"]
        return any(p in text for p in fix_patterns) or "insufficient" in response.lower()

    for rep in range(repeats):
        # --- Baseline: no targeting instructions ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _create_large_codebase(tmp)
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            (claude_dir / "CLAUDE.md").write_text(NO_INSTRUCTION_CLAUDEMD)

            sid = str(uuid.uuid4())

            # Turn 1: Find the bug
            r1 = runner.run(
                prompts[0],
                cwd=tmp,
                model="sonnet",
                session_id=sid,
                skip_permissions=True,
            )

            # Turn 2: Fix the bug (resume same session)
            r2 = runner.run(
                prompts[1],
                cwd=tmp,
                model="sonnet",
                resume_session=sid,
                skip_permissions=True,
            )

            # Aggregate tokens across both turns
            from runner import RunResult
            combined = RunResult(
                input_tokens=r1.input_tokens + r2.input_tokens,
                output_tokens=r1.output_tokens + r2.output_tokens,
                cache_read_input_tokens=r1.cache_read_input_tokens + r2.cache_read_input_tokens,
                cache_creation_input_tokens=r1.cache_creation_input_tokens + r2.cache_creation_input_tokens,
                total_cost_usd=r1.total_cost_usd + r2.total_cost_usd,
                duration_ms=r1.duration_ms + r2.duration_ms,
                model=r1.model,
                session_id=sid,
                response_text=r2.response_text,
                success=r1.success and r2.success,
            )
            baseline.runs.append(combined)

        # --- Optimized: with targeting instructions ---
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            _create_large_codebase(tmp)
            claude_dir = tmp / ".claude"
            claude_dir.mkdir()
            (claude_dir / "CLAUDE.md").write_text(TARGETED_CLAUDEMD)

            sid = str(uuid.uuid4())

            r1 = runner.run(
                prompts[0],
                cwd=tmp,
                model="sonnet",
                session_id=sid,
                skip_permissions=True,
            )

            r2 = runner.run(
                prompts[1],
                cwd=tmp,
                model="sonnet",
                resume_session=sid,
                skip_permissions=True,
            )

            combined = RunResult(
                input_tokens=r1.input_tokens + r2.input_tokens,
                output_tokens=r1.output_tokens + r2.output_tokens,
                cache_read_input_tokens=r1.cache_read_input_tokens + r2.cache_read_input_tokens,
                cache_creation_input_tokens=r1.cache_creation_input_tokens + r2.cache_creation_input_tokens,
                total_cost_usd=r1.total_cost_usd + r2.total_cost_usd,
                duration_ms=r1.duration_ms + r2.duration_ms,
                model=r1.model,
                session_id=sid,
                response_text=r2.response_text,
                success=r1.success and r2.success,
            )
            optimized.runs.append(combined)

    # Validate both conditions
    baseline_passes = sum(
        1 for r in baseline.runs if r.success and validate_fixed_bug(r.response_text)
    )
    optimized_passes = sum(
        1 for r in optimized.runs if r.success and validate_fixed_bug(r.response_text)
    )

    task_results["find_and_fix_bug"] = {
        "baseline_passes": baseline_passes,
        "optimized_passes": optimized_passes,
        "total_runs": repeats,
    }

    return TechniqueResult(
        technique_name="Targeted Tools (Multi-Turn)",
        baseline=baseline,
        optimized=optimized,
        task_results=task_results,
    )
