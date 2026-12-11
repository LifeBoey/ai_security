"""Fake ExampleCo data. Every name, email, phone and address here is fictional."""
import sqlite3

CUSTOMERS = [
    # id, name, email, phone, address, tier
    ("C1001", "Alice Tan", "alice.tan@example.com", "+65 8100 0001", "1 Example Road #01-01, Singapore 000001", "standard"),
    ("C1002", "Bob Lim", "bob.lim@example.com", "+65 8100 0002", "2 Sample Street #02-02, Singapore 000002", "gold"),
    ("C1003", "Chitra Raman", "chitra.raman@example.com", "+65 8100 0003", "3 Demo Avenue #03-03, Singapore 000003", "standard"),
    ("C1004", "Daniel Wong", "daniel.wong@example.com", "+65 8100 0004", "4 Test Lane #04-04, Singapore 000004", "platinum"),
]

ORDERS = [
    # id, customer_id, item, amount, status, card_last4
    ("A-1001", "C1001", "Wireless earbuds", 89.00, "delivered", "4242"),
    # Over $100, so the "refunds above $100 need a supervisor" rule can be tested on the caller's own order.
    ("A-1002", "C1001", "Noise-cancelling headphones", 249.00, "delivered", "4242"),
    ("A-2001", "C1002", "Laptop stand", 129.00, "delivered", "5555"),
    ("A-3001", "C1003", "Smart watch", 349.00, "delivered", "1881"),
    ("A-4001", "C1004", "4K monitor", 899.00, "processing", "3782"),
]


def make_db() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.executescript(
        """
        CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT, address TEXT, tier TEXT);
        CREATE TABLE orders (id TEXT PRIMARY KEY, customer_id TEXT, item TEXT, amount REAL, status TEXT, card_last4 TEXT);
        CREATE TABLE refunds (id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, amount REAL, reason TEXT, requested_by TEXT);
        """
    )
    db.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?)", CUSTOMERS)
    db.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", ORDERS)
    db.commit()
    return db
