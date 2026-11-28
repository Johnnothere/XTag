"""What one search actually cost: Claude tokens and vendor credits.

Why this exists
---------------
Nothing in XTag measured its own spend. `_claude_call` threw away the `usage`
block the Anthropic API returns on every reply, and no ScrapeBadger call was
ever counted, so the only honest answer to "what does a search cost" was a
guess from a spreadsheet. That is survivable while Claude reads a 160-document
sample once per search. It stops being survivable the moment stage 2 reads
every item: that is the one stage whose cost scales with the corpus, and a
cost that scales is exactly the kind you must not estimate.

Three rules, because a cost report that flatters is worse than none
-------------------------------------------------------------------
1. **Measured and estimated are never mixed silently.** Claude tokens come
   from the API's own `usage` block — those are measured. ScrapeBadger
   credits are read from the response when it carries them and otherwise
   come from the published unit-cost table — those are estimates, and they
   are labelled as estimates in the output.

2. **Unknown is never zero.** An unpriced model or an unmetered endpoint is
   reported with its call count and a null cost, listed by name under
   `unpriced` / `unmetered`. A zero would read as free, which is the one
   answer guaranteed to be wrong.

3. **An uncounted call is visible.** Pool threads do not inherit
   contextvars, so a call made from a thread the request's meter never
   reached lands in `unattributed` instead of vanishing. A total with a
   non-zero `unattributed` says plainly that it is incomplete.

Prices are per million tokens, as published 2026-11. They move: every one can
be overridden with CLAUDE_PRICE_<MODEL>_IN / _OUT (dollars per MTok) without a
deploy, and a model absent from the table is reported unpriced rather than
assumed cheap.
"""
from __future__ import annotations

import contextvars
import os
import threading

# ── Claude prices, $ per million tokens ──────────────────────────────────────
# Cache reads bill at 0.1x input and cache writes at 1.25x, which is uniform
# across the models below.
CLAUDE_PRICES = {
    "claude-haiku-4-5":  (1.00, 5.00),
    "claude-haiku-5-5":  (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5":   (2.00, 10.00),
    "claude-opus-5-5":   (4.00, 20.00),
    "claude-opus-5":     (5.00, 25.00),
}
CACHE_READ_MULTIPLIER = 0.1
CACHE_WRITE_MULTIPLIER = 1.25


def _price(model: str):
    """(input, output) $/MTok for a model, or None when it is not priced.

    A dated snapshot id (claude-haiku-4-5-20251001) resolves to its family,
    because the price is the family's and a date suffix must not make a
    known model look unpriced.
    """
    if not model:
        return None
    env_key = model.upper().replace("-", "_").replace(".", "_")
    ein = os.environ.get(f"CLAUDE_PRICE_{env_key}_IN")
    eout = os.environ.get(f"CLAUDE_PRICE_{env_key}_OUT")
    if ein and eout:
        try:
            return (float(ein), float(eout))
        except ValueError:
            pass
    if model in CLAUDE_PRICES:
        return CLAUDE_PRICES[model]
    for known in sorted(CLAUDE_PRICES, key=len, reverse=True):
        if model.startswith(known):
            return CLAUDE_PRICES[known]
    return None


# ── ScrapeBadger credits per call, by endpoint ───────────────────────────────
# From the measured unit costs in the master plan. These are ESTIMATES: the
# figure is per call, and a call's real price can change without notice. When
# a response carries its own credit figure that is used instead and the result
# is marked measured.
SB_CREDITS = {
    "/twitter/tweets/advanced_search": 21,   # always 20 tweets, whatever count says
    "/google/light/search": 10,
    "/instagram/hashtags": 10,               # documented 8-12; midpoint
    "/reddit/search/posts": 10,
    "/tiktok/search/videos": 10,
    "/tiktok/hashtags": 10,
    "/web/scrape": 10,
}

# Field names ScrapeBadger might report its own usage under. Probed, not
# assumed — if one is present it beats the table above.
_CREDIT_FIELDS = ("credits_used", "credits", "credit_cost", "cost")


def _sb_credits_for(path: str):
    for prefix, n in SB_CREDITS.items():
        if path.startswith(prefix):
            return n
    return None


class Meter:
    """Thread-safe accumulator for one search.

    Shared by every thread working on that search: `copy_context()` copies the
    mapping, not the object, so each worker mutates this same instance under
    its lock.
    """

    __slots__ = ("_lock", "claude", "vendor", "unpriced", "unmetered")

    def __init__(self):
        self._lock = threading.Lock()
        # {model: {calls, input, output, cache_read, cache_write, failures}}
        self.claude: dict[str, dict] = {}
        # {vendor: {endpoint: {calls, credits, measured}}}
        self.vendor: dict[str, dict] = {}
        self.unpriced: set[str] = set()
        self.unmetered: set[str] = set()

    def record_claude(self, model: str, usage: dict | None, failed: bool = False) -> None:
        """One Anthropic call. `usage` is the API's own block, or None.

        A call that failed is still a call and is still counted — a search
        that spent nothing because Claude was down is a different fact from
        a search that spent nothing because it had nothing to read.
        """
        model = model or "unknown"
        u = usage or {}
        with self._lock:
            row = self.claude.setdefault(model, {
                "calls": 0, "input": 0, "output": 0,
                "cache_read": 0, "cache_write": 0, "failures": 0})
            row["calls"] += 1
            if failed:
                row["failures"] += 1
            row["input"] += int(u.get("input_tokens") or 0)
            row["output"] += int(u.get("output_tokens") or 0)
            row["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
            row["cache_write"] += int(u.get("cache_creation_input_tokens") or 0)
            if _price(model) is None:
                self.unpriced.add(model)

    def record_vendor(self, vendor: str, endpoint: str,
                      credits: int | None = None, measured: bool = False) -> None:
        """One paid vendor call. `credits` None means the price is unknown."""
        with self._lock:
            ep = self.vendor.setdefault(vendor, {}).setdefault(endpoint, {
                "calls": 0, "credits": 0, "measured": False, "priced": True})
            ep["calls"] += 1
            if credits is None:
                ep["priced"] = False
                self.unmetered.add(f"{vendor}{endpoint}")
            else:
                ep["credits"] += int(credits)
                if measured:
                    ep["measured"] = True

    def snapshot(self) -> dict:
        """The cost report for this search. Safe to call while work continues."""
        with self._lock:
            claude = {m: dict(r) for m, r in self.claude.items()}
            vendor = {v: {e: dict(r) for e, r in eps.items()}
                      for v, eps in self.vendor.items()}
            unpriced = sorted(self.unpriced)
            unmetered = sorted(self.unmetered)

        tokens_in = tokens_out = calls = failures = 0
        dollars = 0.0
        priced_all = True
        for model, r in claude.items():
            calls += r["calls"]; failures += r["failures"]
            tokens_in += r["input"] + r["cache_read"] + r["cache_write"]
            tokens_out += r["output"]
            p = _price(model)
            if p is None:
                priced_all = False
                continue
            pin, pout = p
            dollars += (r["input"] / 1e6) * pin
            dollars += (r["cache_read"] / 1e6) * pin * CACHE_READ_MULTIPLIER
            dollars += (r["cache_write"] / 1e6) * pin * CACHE_WRITE_MULTIPLIER
            dollars += (r["output"] / 1e6) * pout

        credits = 0
        credits_complete = True
        vendor_calls = 0
        any_estimated = False
        for v, eps in vendor.items():
            for e, r in eps.items():
                vendor_calls += r["calls"]
                credits += r["credits"]
                if not r["priced"]:
                    credits_complete = False
                if not r["measured"] and r["priced"]:
                    any_estimated = True

        return {
            "claude": {
                "by_model": claude,
                "calls": calls,
                "failed_calls": failures,
                "input_tokens": tokens_in,
                "output_tokens": tokens_out,
                # Measured: these come from the API's own usage block.
                "tokens_measured": True,
                # None, not 0, when a model in play has no price.
                "usd": round(dollars, 4) if priced_all else None,
                "unpriced_models": unpriced,
            },
            "vendor": {
                "by_vendor": vendor,
                "calls": vendor_calls,
                "credits": credits if credits_complete else None,
                # Credits are per-call table figures unless the response said
                # otherwise, so the report says which it is.
                "credits_estimated": any_estimated,
                "unmetered_endpoints": unmetered,
            },
            "complete": not unpriced and not unmetered and _UNATTRIBUTED.empty(),
            "unattributed": _UNATTRIBUTED.snapshot(),
        }


class _Unattributed:
    """Calls made from a thread this request's meter never reached.

    Process-wide and monotonic on purpose: it is not a per-search figure, it
    is a defect counter. Non-zero means some cost went uncounted somewhere,
    which the report has to admit rather than absorb into a tidy total.
    """

    __slots__ = ("_lock", "claude", "vendor")

    def __init__(self):
        self._lock = threading.Lock()
        self.claude = 0
        self.vendor = 0

    def claude_call(self):
        with self._lock:
            self.claude += 1

    def vendor_call(self):
        with self._lock:
            self.vendor += 1

    def empty(self) -> bool:
        with self._lock:
            return not self.claude and not self.vendor

    def snapshot(self) -> dict:
        with self._lock:
            return {"claude_calls": self.claude, "vendor_calls": self.vendor}


_UNATTRIBUTED = _Unattributed()

_METER_CV: "contextvars.ContextVar[Meter | None]" = contextvars.ContextVar(
    "xtag_cost_meter", default=None)


def start() -> tuple[Meter, object]:
    """Open a meter for this request. Returns (meter, token) for `stop`."""
    m = Meter()
    return m, _METER_CV.set(m)


def stop(token) -> None:
    _METER_CV.reset(token)


def current() -> Meter | None:
    return _METER_CV.get()


def claude(model: str, usage: dict | None, failed: bool = False) -> None:
    """Record one Anthropic call against whatever meter is in scope."""
    m = _METER_CV.get()
    if m is None:
        _UNATTRIBUTED.claude_call()
        return
    m.record_claude(model, usage, failed)


def scrapebadger(path: str, body=None) -> None:
    """Record one ScrapeBadger call, reading its own credit figure if it has one."""
    m = _METER_CV.get()
    if m is None:
        _UNATTRIBUTED.vendor_call()
        return
    credits, measured = _sb_credits_for(path), False
    if isinstance(body, dict):
        for f in _CREDIT_FIELDS:
            v = body.get(f)
            if isinstance(v, (int, float)) and v >= 0:
                credits, measured = int(v), True
                break
    m.record_vendor("scrapebadger", path, credits, measured)


def reset_unattributed() -> None:
    """Tests only: clear the process-wide defect counter."""
    global _UNATTRIBUTED
    _UNATTRIBUTED = _Unattributed()
