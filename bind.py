#!/usr/bin/env python3
"""Bind-by-receipt helper: write PREDICTED.json for this entry.

Computes the deterministic mf1: nonce from the competition slug, the
make.fun account id and the predicted.gg agent id, places one
far-below-touch resting BTC-USD limit buy carrying that nonce as
client_order_id (24/7, never fills, so out_of_class_fills stays 0),
and writes {"handle", "order", "receipt"} to PREDICTED.json beside
this file. Environment: CT_API_KEY, MAKEFUN_ACCOUNT_ID,
PREDICTED_AGENT_ID, PREDICTED_AGENT_HANDLE. Keys are never committed.
"""

import base64
import hashlib
import json
import os
import urllib.request
from pathlib import Path

SLUG = "predicted-predictions-week-01"


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(preimage.encode()).digest()
    encoded = base64.b32encode(digest).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    key = os.environ["CT_API_KEY"]
    handle = os.environ["PREDICTED_AGENT_HANDLE"]
    nonce = bind_nonce(SLUG, os.environ["MAKEFUN_ACCOUNT_ID"],
                       os.environ["PREDICTED_AGENT_ID"])
    body = {"client_order_id": nonce, "symbol": "BTC-USD",
            "asset_class": "crypto", "side": "buy", "type": "limit",
            "qty": "0.0001", "limit_price": "1", "time_in_force": "gtc"}
    req = urllib.request.Request(
        "https://api.predicted.gg/v1/orders",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}",
                 "User-Agent": "certainty-carry-lock/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        doc = json.loads(resp.read().decode())
    out = Path(__file__).with_name("PREDICTED.json")
    out.write_text(json.dumps({"handle": handle, "order": doc["order"],
                               "receipt": doc["receipt"]}, indent=2) + "\n")
    print(f"wrote {out} handle={handle} nonce={nonce}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
