"""The reading stage's cost must land on the case, not on `unattributed`.

Measured on the first live run (Hezbollah, 29 Nov 2026): the cost block came
back `complete: false` with `unattributed.claude_calls: 16` against
`reading.batches: 16`. run_pipeline_stages fanned its batches out with
ThreadPoolExecutor.map, which does not carry contextvars into its workers, so
the meter never reached the threads that spend the most money in a scan.

The figure that was wrong is the one the whole cost layer exists to produce,
so this is a regression test and not a unit test: it goes through the real
run_pipeline_stages, the real read.run and the real pool.
"""
import json, sys
sys.path.insert(0, ".")
import costs, app

P = F = 0
def chk(n, c, e=""):
    global P, F
    if c: P += 1; print(f"  PASS  {n}" + (f"  [{e}]" if e else ""))
    else: F += 1; print(f"  FAIL  {n}  {e}")


# A reading for every slot in a chunk; read.run matches on the model's own
# index, so extra entries are ignored rather than mis-assigned.
_READING = json.dumps([
    {"i": i, "item_type": "original_claim", "stance": "critical",
     "techniques": [], "hook": "h", "call_to_action": None, "audience": None,
     "claims": [{"actor": "A", "action": "acts", "target": f"T{i}",
                 "text": f"claim number {i}"}]}
    for i in range(60)
])

CALLS = {"n": 0, "metered": 0, "threads": set()}

def fake_call(prompt, max_tokens=900, timeout=None):
    """app.py's _claude_call signature: the model is not a parameter, it is
    the module global, which is why the meter has to reach the thread."""
    import threading
    CALLS["n"] += 1
    CALLS["threads"].add(threading.get_ident())
    if costs.current() is not None:
        CALLS["metered"] += 1
    # Bill exactly one input and one output token per call, so the assertion
    # below is an exact count and not a range.
    costs.claude(app.CLAUDE_MODEL or "claude-haiku-5-5",
                 {"input_tokens": 1, "output_tokens": 1})
    return _READING

app._claude_call = fake_call
# Persistence off: this test is about the meter, and db.case_create returning
# None is the documented "Supabase unconfigured" path.
app.db.case_create = lambda *a, **k: None

# title/excerpt, which is what pipeline.read._text_of actually reads — a doc
# carrying only `text` is skipped as unreadable.
docs = [{"id": f"x-{i}",          # claims are tied back through doc["id"]
         "platform": "x", "url": f"https://x/{i}", "account_id": f"a{i%7}",
         "author": f"a{i%7}", "timestamp": "2026-11-20T00:00:00Z", "lang": "en",
         "title": f"document number {i}",
         "excerpt": "says something about the subject",
         "engagement": 100 - i}
        for i in range(60)]
platforms = {"x": {"results": docs}}

print("=== the reading stage bills to the case, not to unattributed ===")
costs.reset_unattributed()
meter, token = costs.start()
try:
    block = app.run_pipeline_stages(platforms, "Hezbollah")
    snap = meter.snapshot()
finally:
    costs.stop(token)

batches = (block.get("reading") or {}).get("batches")
chk("more than one batch ran, so the pool was used", (batches or 0) > 1, str(batches))
chk("every batch ran under the meter",
    CALLS["metered"] == CALLS["n"] and CALLS["n"] > 0,
    f"{CALLS['metered']}/{CALLS['n']}")
import threading
# Not "more than one thread" — with an instant stub one worker can take every
# batch, and a timing-dependent assertion is worse than no assertion. The
# property that matters is that the work left the calling thread at all,
# because that is the only thing contextvars do not follow.
chk("the batches ran off the calling thread",
    CALLS["threads"] and threading.get_ident() not in CALLS["threads"],
    str(len(CALLS["threads"])))
chk("the meter counted every Claude call",
    snap["claude"]["calls"] == CALLS["n"],
    f"{snap['claude']['calls']} vs {CALLS['n']}")
chk("input tokens are the exact expected total",
    snap["claude"]["input_tokens"] == CALLS["n"], str(snap["claude"]["input_tokens"]))
chk("nothing fell through to unattributed",
    snap["unattributed"]["claude_calls"] == 0, json.dumps(snap["unattributed"]))
chk("so the snapshot is complete", snap["complete"] is True, json.dumps(snap)[:200])

print("\n=== the grouping note does not misdescribe a present key ===")
# No embeddings backend is configured in the test environment, so this run
# takes the genuinely-unavailable path and must still say so.
g = block.get("grouping") or {}
chk("non-semantic here", g.get("semantic") is False, json.dumps(g)[:200])
chk("and the note is the unconfigured one", "VOYAGE_API_KEY" in (g.get("note") or ""),
    str(g.get("note")))

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
