"""Stage 3 — the noise gate.

It runs on READINGS, not on text. That is the whole difference between this
and the relevance gate in relevance.py: relevance asks "does this document
mention the subject", before any interpretation, and it stays exactly where
it is. This gate asks "does this document carry anything", and it can only
ask that because stage 2 has read the item.

Nothing is deleted. A removed item keeps its row, its raw JSON and its
place in the count; the gate records a verdict and a reason. The evidence
locker is the items table, and "we collected 1,240 and reported on 310" is
a sentence the report can only make honestly if the other 930 still exist.

An unread item is not noise
---------------------------
An item stage 2 could not read gets the verdict "unread", never "remove".
Those are different facts: one is "we read this and it carries nothing",
the other is "we failed to read this". Collapsing them would let a bad
Claude run look like a clean corpus with less noise in it.
"""
from __future__ import annotations

import re
import unicodedata

# An item type that, read correctly, carries no assertion of its own.
EMPTY_TYPES = {"irrelevant"}

REASONS = {
    "irrelevant": "read as irrelevant to the subject",
    "share_no_claim": "share or repost adding no assertion of its own",
    "duplicate": "same claim already counted from this account",
    "unread": "no reading — see read_error",
}


def _norm(text: str) -> str:
    """Normalise a claim for same-account duplicate detection.

    Unicode-normalised and case-folded so Arabic and Hebrew duplicates match
    as reliably as English ones, and punctuation-stripped so a trailing
    emoji or a different quote mark does not make a repost look original.
    This is a cheap exact-ish match on purpose — cross-language and
    cross-wording matching is stage 4's job, with embeddings.
    """
    s = unicodedata.normalize("NFKC", text or "").casefold()
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _account_of(doc: dict) -> str:
    return (doc.get("author") or doc.get("author_url") or "").strip().casefold()


def run(docs, readings, claims=None, *, log=None) -> dict:
    """Give every document a verdict. Returns verdicts, counts and reasons.

    `claims` is stage 2's claim list; it is what makes "a share that adds a
    claim is not a share" decidable. Without it the share rule falls back to
    the item_type alone, which is the model's own word for it.
    """
    docs = list(docs or [])
    readings = readings or {}

    claims_by_item: dict[str, list[dict]] = {}
    for c in claims or []:
        claims_by_item.setdefault(c.get("item_id"), []).append(c)

    verdicts: dict[str, dict] = {}
    counts = {"keep": 0, "remove": 0, "unread": 0}
    reasons: dict[str, int] = {}
    seen: set[tuple[str, str]] = set()

    # Oldest first, so the item that keeps a claim is the first one that said
    # it, not whichever happened to sort first. The originator of a claim is
    # a finding later in the funnel; it must not be an artefact of ordering.
    def _when(d):
        return (d.get("timestamp") or "", d.get("id") or "")

    for doc in sorted(docs, key=_when):
        doc_id = doc.get("id")
        reading = readings.get(doc_id)

        if not reading or reading.get("read_error") or not reading.get("item_type"):
            verdicts[doc_id] = {"verdict": "unread", "reason": REASONS["unread"]}
            counts["unread"] += 1
            reasons["unread"] = reasons.get("unread", 0) + 1
            continue

        item_type = reading.get("item_type")
        item_claims = claims_by_item.get(doc_id) or []

        verdict, key = "keep", None
        if item_type in EMPTY_TYPES:
            verdict, key = "remove", "irrelevant"
        elif item_type == "share" and not item_claims:
            verdict, key = "remove", "share_no_claim"
        else:
            account = _account_of(doc)
            if account and item_claims:
                fresh = [c for c in item_claims if (account, _norm(c.get("text"))) not in seen]
                if not fresh:
                    verdict, key = "remove", "duplicate"
                else:
                    for c in fresh:
                        seen.add((account, _norm(c.get("text"))))

        if verdict == "keep":
            counts["keep"] += 1
            verdicts[doc_id] = {"verdict": "keep", "reason": None}
        else:
            counts["remove"] += 1
            reasons[key] = reasons.get(key, 0) + 1
            verdicts[doc_id] = {"verdict": "remove", "reason": REASONS[key]}

    total = len(docs)
    out = {
        "verdicts": verdicts,
        "stats": {
            "items": total,
            "kept": counts["keep"],
            "removed": counts["remove"],
            "unread": counts["unread"],
            "removed_by_reason": {REASONS[k] if k in REASONS else k: v
                                  for k, v in reasons.items() if k != "unread"},
        },
    }
    if log:
        log("pipeline.gate: kept %d, removed %d, unread %d of %d",
            counts["keep"], counts["remove"], counts["unread"], total)
    return out


def kept_claims(claims, verdicts) -> list[dict]:
    """The claims that survive the gate, for stage 4 to group.

    Removed items keep their claims in the data; they just do not feed the
    grouping, because a report built on them would be counting noise.
    """
    keep = {k for k, v in (verdicts or {}).items() if v.get("verdict") == "keep"}
    return [c for c in (claims or []) if c.get("item_id") in keep]
