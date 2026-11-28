"""Stage 2 — read every item in full.

This is the stage the whole funnel rests on. Everything downstream consumes
a reading: the gate removes on it, the grouping clusters the claims it
extracts, actor roles and timelines are built from who carried which claim
when. Before it existed, 754 of 777 collected documents carried a single
one-word framing label and nothing else, which is why a search returned
statistics instead of findings.

Batch size
----------
`attach_sentiment` batches 60 items per call, and that works because a
sentiment reply is one word per item. A reading is ~150 output tokens per
item, so 60 items is ~9,000 output tokens in one reply — straight into the
overflow that truncates the JSON (FIXES.md: "Large batches overflow Haiku's
output and break the JSON"). CHUNK is 25 here, ~3,750 output tokens, with
headroom. It is an estimate until the first live run measures it; the
PIPELINE_READ_CHUNK variable exists so it can be tuned without a deploy.

Partial results are kept
------------------------
A batch whose reply truncates mid-array is salvaged by the caller's parser,
which returns the complete leading objects. Those readings are real and are
kept; the items the cut dropped are recorded as failures with a reason. The
alternative — discarding the whole batch — throws away good readings to
punish a cut, and makes coverage look worse than it is.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

PROMPT_VERSION = "read_v1"
_PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt"

CHUNK = max(5, min(60, int(os.environ.get("PIPELINE_READ_CHUNK", "25"))))

# Output budget per call. 25 items x ~150 tokens, plus slack for a long
# claim list on a dense item.
MAX_TOKENS = int(os.environ.get("PIPELINE_READ_MAX_TOKENS", "5000"))

# How much of an item's text the model sees. Long articles are read from the
# top: the assertion is in the lede, and the tail is cost.
TEXT_CHARS = int(os.environ.get("PIPELINE_READ_TEXT_CHARS", "1200"))

ITEM_TYPES = {"original_claim", "news_report", "commentary", "reaction",
              "rebuttal", "share", "irrelevant"}
STANCES = {"supportive", "critical", "neutral", "mixed"}
TECHNIQUES = {"loaded_language", "name_calling", "appeal_to_fear", "flag_waving",
              "doubt", "whataboutism", "exaggeration",
              "causal_oversimplification", "slogans", "appeal_to_authority"}


def prompt_template() -> str:
    """The versioned stage 2 prompt, read from disk.

    A file, not a string literal, so a prompt change is a reviewable diff and
    `prompt_version` on every stored reading points at something readable.
    """
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _text_of(doc: dict) -> str:
    """What the model reads for one document.

    Title and body both matter: a news item's claim is usually in the
    headline, and a bare headline with no body is still a readable item.
    """
    title = (doc.get("title") or "").strip()
    body = (doc.get("excerpt") or "").strip()
    text = f"{title}\n{body}".strip() if title and body else (title or body)
    return text[:TEXT_CHARS]


def _numbered(docs: list[dict], offset: int) -> str:
    """Render a chunk as numbered documents for the prompt."""
    lines = []
    for i, d in enumerate(docs):
        head = f"[{offset + i}] platform={d.get('platform') or '?'}"
        if d.get("language"):
            head += f" lang={d['language']}"
        if d.get("author"):
            head += f" author={d['author']}"
        lines.append(f"{head}\n{_text_of(d)}")
    return "\n\n".join(lines)


def _clean_reading(obj: dict) -> dict:
    """Coerce one model object into a stored reading, dropping what is not real.

    Everything here is a rejection of a value the model may have invented: an
    item_type outside the set, a technique that is not in SemEval's list, a
    claim with no text. A rejected value becomes null, which is honest, rather
    than a nearest match, which would be a quiet fabrication.
    """
    item_type = obj.get("item_type")
    if item_type not in ITEM_TYPES:
        item_type = None

    stance = obj.get("stance")
    if stance not in STANCES:
        stance = None

    techniques = [t for t in (obj.get("techniques") or []) if t in TECHNIQUES]

    def _short(key, limit):
        v = obj.get(key)
        if not isinstance(v, str):
            return None
        v = v.strip()
        return v[:limit] if v else None

    return {
        "item_type": item_type,
        "stance": stance,
        "techniques": techniques[:4],
        "hook": _short("hook", 120),
        "call_to_action": _short("call_to_action", 200),
        "audience": _short("audience", 120),
    }


def _clean_claims(obj: dict, doc: dict) -> list[dict]:
    """The claims of one reading, each tied back to the item it came from."""
    out = []
    for c in (obj.get("claims") or [])[:3]:
        if not isinstance(c, dict):
            continue
        text = (c.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "item_id": doc.get("id"),
            "actor": (c.get("actor") or None),
            "action": (c.get("action") or None),
            "target": (c.get("target") or None),
            "text": text[:400],
            "lang": doc.get("language") or None,
            "platform": doc.get("platform"),
            "author": doc.get("author"),
            "url": doc.get("url"),
            "timestamp": doc.get("timestamp"),
        })
    return out


def run(docs, query, *, call, parse, fence=None, safe_query=None,
        model=None, chunk=None, max_items=None, timeout=None,
        submit=None, log=None) -> dict:
    """Read `docs`, returning readings and claims.

    `call(prompt, max_tokens, timeout=...)` and `parse(text, context)` are
    app.py's `_claude_call` and `_parse_claude_json` — passed in rather than
    imported so this module never depends on Flask. `fence` and `safe_query`
    are `_wrap_documents` and `_safe_query`; without them the corpus is still
    labelled as untrusted, but pass them in production.

    `submit(fn, iterable)` runs the batches concurrently (app.py hands in its
    pooled submitter). Without it they run in order, which is what the tests
    do and what a single-batch run does anyway.

    Never raises. A total failure is an empty result with a reason, not an
    exception into a request handler.
    """
    chunk = chunk or CHUNK
    docs = list(docs or [])
    skipped = 0
    if max_items is not None and len(docs) > max_items:
        skipped = len(docs) - max_items
        docs = docs[:max_items]

    result = {
        "readings": {}, "claims": [],
        "model": model, "prompt_version": PROMPT_VERSION,
        "errors": [],
        "stats": {"items": len(docs), "read": 0, "failed": 0, "batches": 0,
                  "truncated": 0, "skipped": skipped, "coverage": 0.0},
    }
    if not docs:
        return result

    readable = [d for d in docs if _text_of(d)]
    result["stats"]["failed"] += len(docs) - len(readable)
    if len(docs) != len(readable):
        result["errors"].append(f"{len(docs) - len(readable)} items had no text to read")

    batches = [(i, readable[i:i + chunk]) for i in range(0, len(readable), chunk)]
    result["stats"]["batches"] = len(batches)

    template = prompt_template()

    def _one(batch):
        offset, group = batch
        body = _numbered(group, offset)
        body = fence(body) if fence else body
        q = safe_query(query) if safe_query else (query or "")[:200]
        prompt = (
            f"{template}\n\nThe analyst's subject is: {q}\n\n"
            f"{len(group)} documents follow, numbered from {offset}.\n\n{body}"
        )
        try:
            raw = call(prompt, MAX_TOKENS, timeout=timeout)
        except Exception as e:                      # a transport fault is data
            return offset, group, None, str(e)[:200]
        if not raw:
            return offset, group, None, "no reply from Claude"
        parsed = parse(raw, f"pipeline.read[{offset}]")
        if not isinstance(parsed, list):
            return offset, group, None, "reply was not a JSON array"
        return offset, group, parsed, None

    outputs = list(submit(_one, batches)) if submit else [_one(b) for b in batches]

    for offset, group, parsed, err in outputs:
        if err or parsed is None:
            result["stats"]["failed"] += len(group)
            result["errors"].append(f"batch at {offset}: {err or 'unparseable'}")
            for d in group:
                result["readings"][d.get("id")] = {
                    "item_type": None, "stance": None, "techniques": [],
                    "hook": None, "call_to_action": None, "audience": None,
                    "read_error": err or "unparseable",
                }
            continue

        # Index by the model's own "i" rather than by position. A reply that
        # drops or reorders an object would otherwise attach every later
        # reading to the wrong document — a silent corruption that looks like
        # a successful run.
        by_index = {}
        for o in parsed:
            if not isinstance(o, dict):
                continue
            try:
                by_index[int(o.get("i"))] = o
            except (TypeError, ValueError):
                continue

        if len(by_index) < len(group):
            result["stats"]["truncated"] += 1

        for i, d in enumerate(group):
            obj = by_index.get(offset + i)
            if obj is None:
                result["stats"]["failed"] += 1
                result["readings"][d.get("id")] = {
                    "item_type": None, "stance": None, "techniques": [],
                    "hook": None, "call_to_action": None, "audience": None,
                    "read_error": "missing from reply",
                }
                continue
            reading = _clean_reading(obj)
            reading["read_error"] = None
            result["readings"][d.get("id")] = reading
            result["claims"].extend(_clean_claims(obj, d))
            result["stats"]["read"] += 1

    total = result["stats"]["items"]
    result["stats"]["coverage"] = round(result["stats"]["read"] / total, 4) if total else 0.0

    if log and result["errors"]:
        log("pipeline.read: %d/%d read, %d failed (%s)",
            result["stats"]["read"], total, result["stats"]["failed"],
            "; ".join(result["errors"][:3]))
    return result


def apply_to_docs(docs, readings) -> None:
    """Write readings onto the in-memory documents the payload already carries.

    `make_doc` has reserved `stance` and `claims` since the first version and
    nothing ever filled them. The remaining fields are added under `reading`
    so no existing key changes meaning for the current UI.
    """
    for d in docs or []:
        r = readings.get(d.get("id"))
        if not r:
            continue
        d["stance"] = r.get("stance")
        d["reading"] = r
