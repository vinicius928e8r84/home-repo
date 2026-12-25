#!/usr/bin/env bash
set -euo pipefail
mkdir "$1"
cd "$1"
git init -q -b main
git config user.name demo && git config user.email demo@example.com
mkdir -p src/shop/{billing,customers,orders} tests

cat > pyproject.toml <<'X'
[project]
name = "py-shop"
version = "0.1.0"
requires-python = ">=3.11"

[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[dependency-groups]
dev = ["pytest", "pre-commit"]
X
cat > .pre-commit-config.yaml <<'X'
repos:
  - repo: local
    hooks:
      - id: tests
        name: tests
        entry: pytest -q
        language: system
        pass_filenames: false
X
printf '.venv\n__pycache__\n*.egg-info\n.pytest_cache\n' > .gitignore
cat > AGENTS.md <<'X'
# py-shop

Run `pytest -q` before you finish.
X
touch src/shop/__init__.py
cat > src/shop/billing/tax.py <<'X'
def tax_for(cents: int) -> int:
    return round(cents * 0.1)
X
cat > src/shop/billing/__init__.py <<'X'
from shop.billing.tax import tax_for


def total_with_tax(cents: int) -> int:
    return cents + tax_for(cents)
X
cat > src/shop/customers/store.py <<'X'
NAMES = {1: "Ada"}


def find_name(customer: int) -> str | None:
    return NAMES.get(customer)
X
cat > src/shop/customers/__init__.py <<'X'
from shop.customers.store import find_name


def customer_name(customer: int) -> str:
    return find_name(customer) or "unknown"
X
cat > src/shop/orders/__init__.py <<'X'
from shop.billing import total_with_tax
from shop.customers import customer_name


def describe_order(customer: int, cents: int) -> str:
    return f"{customer_name(customer)} owes {total_with_tax(cents)}"
X
cat > tests/test_orders.py <<'X'
from shop.orders import describe_order


def test_describes_an_order():
    assert describe_order(1, 1000) == "Ada owes 1100"
X
python3 -m venv .venv
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e . --group dev
pre-commit install
git add -A
git commit -qm "Small shop"
