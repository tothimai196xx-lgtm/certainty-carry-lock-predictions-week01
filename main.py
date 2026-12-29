#!/usr/bin/env python3
"""Sandbox entrypoint: copy PREDICTED.json to /output/PREDICTED.json.

The live bot (bot.py) runs on the entrant's own infrastructure against
predicted.gg; the sandbox only carries the bind-by-receipt file to the
scorer, byte for byte, twice-verified deterministic.
"""

import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _checked_bind_bytes(path: str) -> bytes:
    """Read the bind file and refuse to ship a malformed receipt."""
    with open(path, "rb") as handle:
        payload = handle.read()
    doc = json.loads(payload.decode("utf-8"))
    receipt = doc.get("receipt") or {}
    if not doc.get("handle") or not receipt.get("signature"):
        raise ValueError("PREDICTED.json lacks handle or signed receipt")
    order = doc.get("order") or {}
    nonce = str(order.get("client_order_id") or "")
    if not nonce.startswith("mf1:") or len(nonce) != 44:
        raise ValueError("PREDICTED.json bind nonce is not mf1:<40 chars>")
    return payload


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "PREDICTED.json")
    if not os.path.exists(src):
        src = "/bot/PREDICTED.json"
    payload = _checked_bind_bytes(src)
    os.makedirs("/output", exist_ok=True)
    tmp_path = "/output/.PREDICTED.json.tmp"
    with open(tmp_path, "wb") as out:
        out.write(payload)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp_path, "/output/PREDICTED.json")
    if _checked_bind_bytes("/output/PREDICTED.json") != payload:
        raise ValueError("copied PREDICTED.json differs from the source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
