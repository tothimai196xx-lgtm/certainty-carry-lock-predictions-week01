#!/usr/bin/env python3
"""Certainty Carry Lock — live prediction-market bot for predicted.gg.

Race: predicted-predictions-week-01 (MPPM gamma=10, top 25 share $100,
deadline 2027-01-02T23:47Z). Agent: certainty-carry-lock.

Why this shape (live field, day ~2 of the week): the board is bimodal.
Only ~8% of valid entries were positive and the #25 paid cutoff sat near
+0.65% return, while the top few were +18%..+95% from ONE geopolitical
event cluster carried at size. A diversified near-certain harvest spread
thin (the crowded "near-certain" template, ~11-12% of titles in both the
top and the rest) earns at most the thin tail: at a 50% spend cap and a
0.985 average ask it makes ~+0.76% if everything resolves, barely over
the bar, and one bad contract erases it. So this bot does the opposite
of thin: it concentrates in the single richest near-certain cluster
resolving inside the window, at a size that can actually clear the bar,
and uses the rest of the book only as ballast.

Live re-scan 2026-12-29 ~13:09Z (128 open instruments, all mapped):
the Cuba cluster is that cluster — NO contracts at 0.969 (U.S. invade
Cuba in 2026, vol24 ~1.40M), 0.975-0.992 (Diaz-Canel out / in custody,
Raul Castro custody, regime falls), all resolving 2027-01-01T04:59Z,
combined vol24 ~2.9M. Ballast resolving the same morning: BTC dip/reach
NOs 0.91-0.987, Israel x Iran ceasefire YES 0.979, US x Iran ceasefire
YES 0.930, AI-model NOs 0.871-0.995, Venezuela leader contracts
0.994/0.997, leader-out NOs 0.998-0.999. After the 01/01 settlements
the freed cash redeploys into the next carry shelf (Fed January NOs
0.994-0.997, Avengers NO 0.998, Cuba-by-Jan-31 NO ~0.94, French
election NOs ~0.956, Taiwan-2027 NO ~0.92), whose marks drift toward
certainty into the 02/01 deadline.

Rules the bot enforces every cycle:
  * Ask band 0.88-0.996, spread <= 0.02, vol24 >= $30k, contract ends
    at least 6h out. No longshots, no coin flips: every position is a
    near-certain carry, paid in full, max loss = premium paid.
  * Weight by carry yield (1-ask)/ask tempered by log volume, with a
    resolving-inside-the-window bonus; per-symbol cap 18% of equity,
    cluster caps (Cuba 48%, BTC 14%, Iran 12%, AI 8%, Venezuela 8%,
    Fed 14%, leaders/other 16%), total spend cap 85% of equity before
    the 01/01 settlements and 72% after (second shelf is mark-to-
    market, not settlement, so it carries less).
  * Sliced entry: at most 6% of equity per symbol per order (venue cap
    is 25%), at least 25 minutes between adds to one symbol, and a
    symbol is paused if its filled average cost prints above 0.996 —
    thin top-of-book must not turn a 0.97 carry into a 0.999 one.
  * Exits: sell into bid >= 0.9985 (carry harvested, recycle the
    cash); thesis-break exit if bid falls 0.10 below average cost
    (the event is happening — gamma=10 punishes riding it to zero);
    no new opens in the last 6h before the deadline; everything still
    open at the deadline counts at its mark, so there is no forced
    flatten into a thin book.
  * UTC-day bank lock: once the day is +0.9% or better, stop opening
    (protect the split MPPM actually scores); at -1.5% on the day,
    stop opening too and let the carry resolve.
  * Every race order is tagged mf1.<commit8>.<n> with a persisted,
    monotonically increasing counter. Prediction contracts only, so
    out_of_class_fills stays 0. The bind order lives in bind.py.

Prices come from Polymarket's public gamma + CLOB APIs (predicted.gg
serves no quotes); orders, account and positions come from
https://api.predicted.gg with the agent key from the environment.
Stdlib only. Keys are never committed.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "").lower()
STATE_PATH = os.environ.get("STATE_PATH", "predictions-week01-state.json")
POLL_SEC = int(os.environ.get("POLL_SEC", "300"))
DEADLINE = datetime(2027, 1, 2, 23, 47, tzinfo=timezone.utc).timestamp()
SETTLE_PIVOT = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc).timestamp()
UA = {"User-Agent": "certainty-carry-lock/1.0", "Accept": "application/json",
      "Content-Type": "application/json"}

ASK_MIN, ASK_MAX = 0.88, 0.996
SPREAD_MAX = 0.02
VOL24_MIN = 30_000.0
SYMBOL_CAP = 0.18
SLICE = 0.06            # max equity fraction per order
ADD_GAP_SEC = 25 * 60   # min seconds between adds to one symbol
MAX_PICKS = 18
CLUSTER_CAPS = {
    "cuba": 0.48, "btc": 0.14, "iran": 0.12, "ai": 0.08,
    "venezuela": 0.08, "fed": 0.14, "leaders": 0.16, "other": 0.16,
}
CLUSTER_KEYS = [
    ("cuba", ("CUBA", "DIAZ_CANEL", "DAZ_CANEL", "CASTRO")),
    ("btc", ("BITCOIN", "HYPERLIQUID")),
    ("iran", ("IRAN", "ISRAEL", "HORMUZ", "BAB_EL_MANDEB")),
    ("ai", ("AI_MODEL", "OPENAI", "ANTHROPIC", "GOOGLE_HAVE", "XAI")),
    ("venezuela", ("VENEZUE", "MADURO", "DELCY")),
    ("fed", ("FED_", "FEDERAL")),
    ("leaders", ("OUT_AS", "OUT_BEFORE", "OUT_AS_PRESIDENT", "TAIWAN",
                 "AVENGERS", "FRENCH", "WIN_THE_2028", "SATOSHI")),
]


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{ts} {msg}", flush=True)


def fetch(url: str, payload=None, auth: bool = False):
    headers = dict(UA)
    if auth:
        headers["Authorization"] = f"Bearer {KEY}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def api(path: str, payload=None):
    return fetch(API + path, payload=payload, auth=True)


def cluster_of(symbol: str) -> str:
    for name, keys in CLUSTER_KEYS:
        if any(k in symbol for k in keys):
            return name
    return "other"


def contract_symbol(slug: str, side: str, token: str) -> str:
    """predicted.gg symbol for one side of a Polymarket market."""
    suffix = f"_{side}.POLYMARKET"
    name = re.sub(r"[^A-Z0-9]+", "_", slug.upper()).strip("_")
    room = 64 - len(suffix)
    if len(name) > room:
        digest = hashlib.sha256(f"{name}:{token}".encode()).hexdigest()[:8].upper()
        name = f"{name[:room - 9].rstrip('_')}_{digest}"
    return name + suffix


class State:
    def __init__(self):
        self.seq = int(time.time())
        self.day = ""
        self.day_open_equity = 0.0
        self.last_add: dict[str, float] = {}
        self.token_map: dict[str, dict] = {}
        self.token_map_at = 0.0
        self.load()

    def load(self):
        try:
            doc = json.load(open(STATE_PATH))
        except (OSError, ValueError):
            return
        self.seq = max(self.seq, int(doc.get("seq", 0)))
        self.day = doc.get("day", "")
        self.day_open_equity = float(doc.get("day_open_equity", 0.0))
        self.last_add = {k: float(v) for k, v in doc.get("last_add", {}).items()}
        self.token_map = doc.get("token_map", {})
        self.token_map_at = float(doc.get("token_map_at", 0.0))

    def save(self):
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"seq": self.seq, "day": self.day,
                       "day_open_equity": self.day_open_equity,
                       "last_add": self.last_add,
                       "token_map": self.token_map,
                       "token_map_at": self.token_map_at}, fh)
        os.replace(tmp, STATE_PATH)


def refresh_token_map(state: State, wanted: set[str]) -> None:
    """Map predicted.gg symbols to Polymarket tokens via gamma (6h cache)."""
    if state.token_map and time.time() - state.token_map_at < 6 * 3600 \
            and wanted <= set(state.token_map):
        return
    found: dict[str, dict] = {}
    for offset in range(0, 1000, 100):
        markets = fetch("https://gamma-api.polymarket.com/markets?active=true"
                        "&closed=false&order=volume24hr&ascending=false"
                        f"&limit=100&offset={offset}")
        for m in markets:
            toks = m.get("positionIds" if m.get("version") == "v2"
                         else "clobTokenIds") or []
            if isinstance(toks, str):
                toks = json.loads(toks)
            if not m.get("slug") or len(toks) != 2:
                continue
            for side, tok in zip(("YES", "NO"), toks):
                sym = contract_symbol(m["slug"], side, tok)
                if sym in wanted:
                    end = 0.0
                    if m.get("endDate"):
                        try:
                            end = datetime.fromisoformat(
                                m["endDate"].replace("Z", "+00:00")).timestamp()
                        except ValueError:
                            end = 0.0
                    found[sym] = {"token": tok, "end": end,
                                  "vol24": float(m.get("volume24hr") or 0.0)}
        if len(markets) < 100 or len(found) == len(wanted):
            break
    if found:
        state.token_map = found
        state.token_map_at = time.time()
        log(f"token map refreshed: {len(found)}/{len(wanted)} mapped")


def fetch_books(tokens: list[str]) -> dict[str, tuple[float, float]]:
    books: dict[str, tuple[float, float]] = {}
    for i in range(0, len(tokens), 100):
        chunk = tokens[i:i + 100]
        for doc in fetch("https://clob.polymarket.com/books",
                         [{"token_id": t} for t in chunk]):
            bids = [float(x["price"]) for x in doc.get("bids") or []]
            asks = [float(x["price"]) for x in doc.get("asks") or []]
            if bids and asks:
                books[doc["asset_id"]] = (max(bids), min(asks))
    return books


def scan(state: State) -> list[dict]:
    """Eligible near-certain carries, best first."""
    listed, cursor = [], ""
    while True:
        path = "/v1/instruments?asset_class=prediction&resolution_status=open&limit=500"
        if cursor:
            path += f"&cursor={cursor}"
        page = api(path)
        listed += [i for i in page["items"]
                   if i.get("tradable") and not i.get("close_only")]
        cursor = page.get("next_cursor") if page.get("has_more") else ""
        if not cursor:
            break
    wanted = {i["symbol"] for i in listed}
    refresh_token_map(state, wanted)
    rows = {s: v for s, v in state.token_map.items() if s in wanted}
    books = fetch_books([v["token"] for v in rows.values()])
    now = time.time()
    picks = []
    for sym, meta in rows.items():
        book = books.get(meta["token"])
        if not book:
            continue
        bid, ask = book
        if not (ASK_MIN <= ask <= ASK_MAX):
            continue
        if ask - bid > SPREAD_MAX or meta["vol24"] < VOL24_MIN:
            continue
        if meta["end"] and meta["end"] < now + 6 * 3600:
            continue
        carry = (1.0 - ask) / ask
        # Settlement inside the window pays in full; a later end only
        # marks toward certainty, so it earns a smaller weight.
        in_window = 1.0 if meta["end"] and meta["end"] <= DEADLINE else 0.45
        score = (carry ** 0.7) * math.log10(meta["vol24"]) * in_window
        picks.append({"symbol": sym, "bid": bid, "ask": ask,
                      "vol24": meta["vol24"], "end": meta["end"],
                      "cluster": cluster_of(sym), "score": score})
    picks.sort(key=lambda p: -p["score"])
    return picks[:MAX_PICKS]


def targets(picks: list[dict], equity: float, now: float) -> dict[str, float]:
    """Dollar target per symbol under symbol/cluster/total caps."""
    total_cap = 0.85 if now < SETTLE_PIVOT else 0.72
    total_score = sum(p["score"] for p in picks) or 1.0
    out: dict[str, float] = {}
    cluster_used: dict[str, float] = {}
    spent = 0.0
    for p in picks:
        want = equity * total_cap * p["score"] / total_score
        cap = min(equity * SYMBOL_CAP,
                  equity * CLUSTER_CAPS[p["cluster"]]
                  - cluster_used.get(p["cluster"], 0.0),
                  equity * total_cap - spent)
        take = max(0.0, min(want, cap))
        if take < equity * 0.008:      # dust positions waste fills
            continue
        out[p["symbol"]] = take
        cluster_used[p["cluster"]] = cluster_used.get(p["cluster"], 0.0) + take
        spent += take
    return out


def positions() -> dict[str, dict]:
    out = {}
    for item in api("/v1/positions").get("items", []):
        qty = float(item.get("qty") or 0.0)
        if qty > 0:
            out[item["symbol"]] = {
                "qty": qty,
                "qty_text": str(item.get("qty")),
                "avg": float(item.get("avg_cost") or 0.0),
                "mark": float(item.get("mark_price") or item.get("avg_cost") or 0.0),
            }
    return out


def place(state: State, symbol: str, side: str, notional=None, qty_text=None):
    state.seq += 1
    cid = f"mf1.{COMMIT8}.{state.seq}"
    body = {"client_order_id": cid, "symbol": symbol,
            "asset_class": "prediction", "side": side, "type": "market",
            "time_in_force": "gtc"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = qty_text
    try:
        doc = api("/v1/orders", payload=body)
    except urllib.error.HTTPError as exc:
        log(f"order refused {cid} {side} {symbol}: HTTP {exc.code} "
            f"{exc.read().decode('utf-8', 'replace')[:200]}")
        return False
    order = doc.get("order") or {}
    log(f"order {cid} {side} {symbol} "
        f"{('$%.2f' % notional) if notional else qty_text} "
        f"status={order.get('status')} filled={order.get('filled_qty')}")
    state.save()
    return True


def cycle(state: State) -> None:
    now = time.time()
    account = api("/v1/account")
    equity = float(account.get("equity") or 0.0)
    cash = float(account.get("cash") or 0.0)
    if equity <= 0:
        log("equity unavailable, skipping cycle")
        return
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state.day != today:
        state.day, state.day_open_equity = today, equity
    day_ret = equity / state.day_open_equity - 1.0 if state.day_open_equity else 0.0
    held = positions()
    held_value = sum(p["qty"] * p["mark"] for p in held.values())
    log(f"equity={equity:,.2f} cum={equity / 100000 - 1:+.3%} day={day_ret:+.3%} "
        f"cash={cash:,.0f} held={len(held)} pos_value={held_value:,.0f}")

    picks = scan(state)
    by_symbol = {p["symbol"]: p for p in picks}

    # Exits first: harvested carry and thesis breaks.
    for sym, pos in list(held.items()):
        pick = by_symbol.get(sym)
        bid = pick["bid"] if pick else pos["mark"]
        if bid >= 0.9985:
            log(f"harvest {sym} bid={bid:.3f} avg={pos['avg']:.3f}")
            place(state, sym, "sell", qty_text=pos["qty_text"])
        elif pos["avg"] and bid <= pos["avg"] - 0.10:
            log(f"thesis-break {sym} bid={bid:.3f} avg={pos['avg']:.3f}")
            place(state, sym, "sell", qty_text=pos["qty_text"])

    if now > DEADLINE - 6 * 3600:
        log("inside final 6h: no new opens, marks carry to the deadline")
        state.save()
        return
    if day_ret >= 0.009:
        log(f"day bank lock at {day_ret:+.3%}: no new opens today")
        state.save()
        return
    if day_ret <= -0.015:
        log(f"day stop at {day_ret:+.3%}: no new opens today")
        state.save()
        return

    goal = targets(picks, equity, now)
    log("targets " + ", ".join(
        f"{s.split('_')[0]}..{s[-14:]}=${v:,.0f}@{by_symbol[s]['ask']:.3f}"
        for s, v in sorted(goal.items(), key=lambda kv: -kv[1])[:10]))
    for sym, want in sorted(goal.items(), key=lambda kv: -kv[1]):
        pos = held.get(sym)
        have = pos["qty"] * pos["avg"] if pos else 0.0
        gap = want - have
        if gap < equity * 0.008:
            continue
        if now - state.last_add.get(sym, 0.0) < ADD_GAP_SEC and pos:
            continue
        if pos and pos["avg"] > 0.996:
            log(f"pause {sym}: filled avg {pos['avg']:.3f} above carry band")
            continue
        slice_usd = min(gap, equity * SLICE, cash * 0.9)
        if slice_usd < 50:
            continue
        if place(state, sym, "buy", notional=slice_usd):
            state.last_add[sym] = now
            cash -= slice_usd
    state.save()


def selftest() -> int:
    assert cluster_of("WILL_THE_US_INVADE_CUBA_IN_2026_NO.POLYMARKET") == "cuba"
    assert cluster_of("WILL_BITCOIN_DIP_TO_40000_NO.POLYMARKET") == "btc"
    assert cluster_of("WILL_THE_FED_DECREASE_INTEREST_RATES_NO.POLYMARKET") == "fed"
    sym = contract_symbol("will-the-us-invade-cuba-in-2026", "NO", "123")
    assert sym == "WILL_THE_US_INVADE_CUBA_IN_2026_NO.POLYMARKET", sym
    long_sym = contract_symbol("a-very-long-market-slug-" * 6, "YES", "999")
    assert len(long_sym) <= 64, long_sym
    picks = [
        {"symbol": "CUBA_A_NO.POLYMARKET", "ask": 0.969, "bid": 0.968,
         "vol24": 1_400_000, "end": SETTLE_PIVOT, "cluster": "cuba",
         "score": 0.20},
        {"symbol": "CUBA_B_NO.POLYMARKET", "ask": 0.98, "bid": 0.979,
         "vol24": 400_000, "end": SETTLE_PIVOT, "cluster": "cuba",
         "score": 0.12},
        {"symbol": "BITCOIN_A_NO.POLYMARKET", "ask": 0.985, "bid": 0.983,
         "vol24": 150_000, "end": SETTLE_PIVOT, "cluster": "btc",
         "score": 0.06},
    ]
    goal = targets(picks, 100_000.0, SETTLE_PIVOT - 86400)
    assert goal["CUBA_A_NO.POLYMARKET"] <= 18_000 + 1, goal
    assert sum(v for k, v in goal.items() if k.startswith("CUBA")) <= 48_000 + 1
    assert sum(goal.values()) <= 85_000 + 1
    print("selftest ok", {k: round(v) for k, v in goal.items()})
    return 0


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    if not KEY or not re.fullmatch(r"[0-9a-f]{8}", COMMIT8):
        log("CT_API_KEY and RACE_COMMIT8 (8 hex) are required")
        return 1
    state = State()
    log(f"certainty-carry-lock starting poll={POLL_SEC}s commit8={COMMIT8}")
    while True:
        try:
            cycle(state)
        except Exception as exc:  # keep racing through transient API errors
            log(f"cycle error: {exc!r}")
        if os.environ.get("ONCE") == "1":
            break
        time.sleep(POLL_SEC)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
