"""Quick check of a running service. Usage: python3 scripts/smoke.py http://127.0.0.1:8081"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
failed = 0


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, json.loads(res.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError) as e:
        return 0, str(e)


def check(name, ok, got):
    global failed
    if not ok:
        failed += 1
    print("%s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "   got: %s" % (got,)))


got = call("GET", "/health")
check("health", got[0] == 200, got)

got = call("GET", "/customers/7")
check("read a customer", got[0] == 200 and (got[1] or {}).get("id") == 7, got)

got = call("GET", "/customers/7/orders")
check("read their orders", got[0] == 200 and isinstance(got[1], list) and len(got[1]) > 0, got)

got = call("GET", "/reports/revenue?month=2026-10")
check("revenue report", got[0] == 200 and (got[1] or {}).get("revenue", 0) > 0, got)

email = "smoke-%d@example.com" % time.time()
got = call("POST", "/customers", {"email": email, "name": "Smoke Test"})
check("create a customer", got[0] == 200 and (got[1] or {}).get("email") == email, got)
cid = (got[1] or {}).get("id") if isinstance(got[1], dict) else None

got = call("POST", "/subscriptions", {"customer_id": cid, "plan": "house", "next_bill": "2099-01-01"})
check("create a subscription", got[0] == 200 and (got[1] or {}).get("status") == "active", got)
sid = (got[1] or {}).get("id") if isinstance(got[1], dict) else None

got = call("POST", "/subscriptions/%s/cancel" % sid)
check("cancel it", got[0] == 200 and (got[1] or {}).get("status") == "cancelled", got)

print("\n%s" % ("all passed" if not failed else "%d failed" % failed))
sys.exit(1 if failed else 0)
