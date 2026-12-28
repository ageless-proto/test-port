"""Beanpost: coffee subscriptions. Run: python3 legacy/app.py"""
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ["TZ"] = "America/New_York"
time.tzset()

DB = os.environ.get("BEANPOST_DB", "run/legacy.db")
PORT = int(os.environ.get("PORT", "8080"))


def db():
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def money(v):
    try:
        return float(str(v).replace("$", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def day(v):
    s = str(v or "").strip()
    if s.isdigit():
        return datetime.fromtimestamp(int(s)).date()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def iso(v):
    d = day(v)
    return d.isoformat() if d else None


def customer_json(c):
    out = {
        "id": c["id"],
        "email": c["email"],
        "name": c["name"],
        "country": c["country"],
        "created": iso(c["created"]),
    }
    if c["phone"] is not None:
        out["phone"] = c["phone"]
    return out


def bill_amount(conn, s):
    plan = conn.execute("SELECT * FROM plans WHERE code = ?", (s["plan"],)).fetchone()
    price = money(s["price"]) or money(plan["price"])
    discount = s["discount"] or plan["default_discount"] or 0
    return round(price * (1 - float(discount) / 100), 2)


def subscription_json(conn, s):
    return {
        "id": s["id"],
        "customer_id": s["customer_id"],
        "plan": s["plan"],
        "price": money(s["price"]),
        "discount": s["discount"],
        "next_amount": bill_amount(conn, s),
        "status": s["status"],
        "next_bill": iso(s["next_bill"]),
    }


def order_json(o):
    return {
        "id": o["id"],
        "customer_id": o["customer_id"],
        "subscription_id": o["subscription_id"],
        "total": money(o["total"]),
        "status": o["status"],
        "order_date": iso(o["order_date"]),
    }


def charge(customer_id, amount):
    # stub for the card processor. It takes the money straight away, in the currency of the card's country.
    return "ch_%s_%s" % (customer_id, int(time.time() * 1000))


def find_customers(conn, q, body):
    email = q.get("email", "")
    rows = conn.execute("SELECT * FROM customers WHERE email = ? ORDER BY id", (email,))
    return 200, [customer_json(c) for c in rows]


def get_customer(conn, q, body, id):
    c = conn.execute("SELECT * FROM customers WHERE id = ?", (id,)).fetchone()
    if not c:
        return 200, {"error": "not found"}
    return 200, customer_json(c)


def create_customer(conn, q, body):
    if not body.get("email"):
        return 400, {"error": "email required"}
    cur = conn.execute(
        "INSERT INTO customers (email, name, phone, country, created, source) VALUES (?,?,?,?,?,?)",
        (body["email"], body.get("name"), body.get("phone"), body.get("country") or "US",
         datetime.now().strftime("%Y-%m-%d"), "web"),
    )
    return get_customer(conn, q, body, cur.lastrowid)


def delete_customer(conn, q, body, id):
    conn.execute("DELETE FROM subscriptions WHERE customer_id = ?", (id,))
    conn.execute("DELETE FROM customers WHERE id = ?", (id,))
    return 200, {"ok": True}


def customer_subscriptions(conn, q, body, id):
    rows = conn.execute("SELECT * FROM subscriptions WHERE customer_id = ? ORDER BY id", (id,))
    return 200, [subscription_json(conn, s) for s in rows]


def customer_orders(conn, q, body, id):
    rows = conn.execute("SELECT * FROM orders WHERE customer_id = ? ORDER BY id", (id,))
    return 200, [order_json(o) for o in rows]


def get_subscription(conn, q, body, id):
    s = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (id,)).fetchone()
    if not s:
        return 200, {"error": "not found"}
    return 200, subscription_json(conn, s)


def create_subscription(conn, q, body):
    plan = conn.execute("SELECT * FROM plans WHERE code = ?", (body.get("plan"),)).fetchone()
    if not plan:
        return 400, {"error": "unknown plan"}
    cur = conn.execute(
        "INSERT INTO subscriptions (customer_id, plan, price, discount, status, next_bill) VALUES (?,?,?,?,?,?)",
        (body.get("customer_id"), plan["code"], body.get("price", plan["price"]), body.get("discount"),
         "active", body.get("next_bill") or datetime.now().strftime("%Y-%m-%d")),
    )
    return get_subscription(conn, q, body, cur.lastrowid)


def update_subscription(conn, q, body, id):
    if "discount" in body:
        conn.execute("UPDATE subscriptions SET discount = ? WHERE id = ?", (body["discount"], id))
    if "price" in body:
        conn.execute("UPDATE subscriptions SET price = ? WHERE id = ?", (body["price"], id))
    return get_subscription(conn, q, body, id)


def skip_subscription(conn, q, body, id):
    s = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (id,)).fetchone()
    if not s or not day(s["next_bill"]):
        return 200, {"error": "not found"}
    after = day(s["next_bill"]) + timedelta(days=30)
    conn.execute("UPDATE subscriptions SET next_bill = ? WHERE id = ?", (after.isoformat(), id))
    return get_subscription(conn, q, body, id)


def cancel_subscription(conn, q, body, id):
    conn.execute("UPDATE subscriptions SET status = 'cancelled', cancelled = ? WHERE id = ?",
                 (datetime.now().strftime("%Y-%m-%d"), id))
    return get_subscription(conn, q, body, id)


def run_billing(conn, q, body):
    today = day(body.get("date")) or datetime.now().date()
    billed, total = [], 0.0
    for s in conn.execute("SELECT * FROM subscriptions WHERE status = 'active' ORDER BY id").fetchall():
        due = day(s["next_bill"])
        if not due or due > today:
            continue
        amount = bill_amount(conn, s)
        ref = charge(s["customer_id"], amount)
        cur = conn.execute(
            "INSERT INTO orders (customer_id, subscription_id, total, status, order_date, charge_ref) VALUES (?,?,?,?,?,?)",
            (s["customer_id"], s["id"], amount, "paid", today.isoformat(), ref),
        )
        conn.execute("UPDATE subscriptions SET next_bill = ? WHERE id = ?",
                     ((due + timedelta(days=30)).isoformat(), s["id"]))
        conn.commit()
        billed.append(cur.lastrowid)
        total += amount
    return 200, {"date": today.isoformat(), "billed": len(billed), "total": round(total, 2), "order_ids": billed}


def revenue(conn, q, body):
    month = q.get("month", "")
    count, total = 0, 0.0
    for o in conn.execute("SELECT * FROM orders WHERE status = 'paid'"):
        if (iso(o["order_date"]) or "").startswith(month):
            count += 1
            total += money(o["total"])
    return 200, {"month": month, "orders": count, "revenue": round(total, 2)}


ROUTES = [
    ("GET", r"/health", lambda conn, q, body: (200, {"ok": True})),
    ("GET", r"/customers", find_customers),
    ("POST", r"/customers", create_customer),
    ("GET", r"/customers/(\d+)", get_customer),
    ("DELETE", r"/customers/(\d+)", delete_customer),
    ("GET", r"/customers/(\d+)/subscriptions", customer_subscriptions),
    ("GET", r"/customers/(\d+)/orders", customer_orders),
    ("POST", r"/subscriptions", create_subscription),
    ("GET", r"/subscriptions/(\d+)", get_subscription),
    ("PATCH", r"/subscriptions/(\d+)", update_subscription),
    ("POST", r"/subscriptions/(\d+)/skip", skip_subscription),
    ("POST", r"/subscriptions/(\d+)/cancel", cancel_subscription),
    ("POST", r"/billing/run", run_billing),
    ("GET", r"/reports/revenue", revenue),
]


class Handler(BaseHTTPRequestHandler):
    def handle_any(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        size = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(size)) if size else {}
        except ValueError:
            return self.reply(400, {"error": "bad json"})
        for method, pattern, fn in ROUTES:
            m = re.fullmatch(pattern, url.path)
            if m and method == self.command:
                conn = db()
                try:
                    code, out = fn(conn, q, body, *map(int, m.groups()))
                    conn.commit()
                finally:
                    conn.close()
                return self.reply(code, out)
        self.reply(404, {"error": "no such route"})

    do_GET = do_POST = do_PATCH = do_DELETE = handle_any

    def reply(self, code, out):
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print("legacy on :%d using %s" % (PORT, DB), flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
