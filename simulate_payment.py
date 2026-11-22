import hashlib
import hmac
import json
import sys
import urllib.request

SECRET = "dev-webhook-secret"  # <-- your PAYMENTS_WEBHOOK_SECRET (from .env)
BASE = "http://localhost:8000"

reference = sys.argv[1]  # e.g. PAY-1A2B3C4D5E6F
result = sys.argv[2] if len(sys.argv) > 2 else "SUCCESS"  # or FAILED

body = json.dumps(
    {
        "event_id": "evt_" + reference,
        "kind": "payment",
        "reference": reference,
        "status": result,
    }
).encode()
sig = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

req = urllib.request.Request(
    f"{BASE}/api/v1/payments/webhooks/mock/",
    data=body,
    headers={"Content-Type": "application/json", "X-Signature": sig},
    method="POST",
)
with urllib.request.urlopen(req) as r:
    print(r.status, r.read().decode())
