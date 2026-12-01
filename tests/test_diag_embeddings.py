# /api/diag/embeddings — the difference between a key being SET and a key WORKING.
#
# The 29 Nov runs had VOYAGE_API_KEY set and /api/status said `semantic: true`,
# while every embed call returned HTTP 429. This route exists so that gap is
# observable for ~40 embedding tokens rather than a full scan, and these checks
# hold it to that: a failed call must report ok:false and say what it costs the
# analysis, and a working one must report the width the claims column expects.
import sys, os
os.environ.setdefault("XTAG_ROLE", "console")
import app

P = F = 0
def chk(n, c, e=""):
    global P, F
    if c: P += 1; print(f"  PASS  {n}" + (f"  [{e}]" if e else ""))
    else: F += 1; print(f"  FAIL  {n}  {e}")

CLIENT = app.app.test_client()
_real_embed = app.embeddings.embed
_real_err   = app.embeddings.last_error
_real_stat  = app.embeddings.status


def restore():
    app.embeddings.embed = _real_embed
    app.embeddings.last_error = _real_err
    app.embeddings.status = _real_stat


print("\n=== a configured backend that fails says so, and says what it costs ===")
app.embeddings.embed = lambda texts: (None, "voyage:failed")
app.embeddings.last_error = lambda: {"backend": "voyage", "message": "HTTP 429"}
r = CLIENT.get("/api/diag/embeddings")
d = r.get_json()
chk("200, not a 500", r.status_code == 200, str(r.status_code))
chk("ok is false", d["ok"] is False)
chk("the backend is named", d["backend"] == "voyage:failed", d["backend"])
chk("the vendor's reason is carried", "429" in str(d["error"]))
chk("the effect on the analysis is stated", "identical text" in d["effect"])
chk("no pairs are invented", "pairs" not in d)
restore()


print("\n=== a working backend reports distances and the schema width ===")
# Four orthogonal-ish unit vectors, hand-built so the distances are known
# exactly: en|ar are made identical, so they must merge at any threshold, and
# control is made orthogonal to them, so it must not merge at any threshold
# below 1.0. This asserts the route's arithmetic, not Voyage's quality.
DIM = 512
def vec(axis, dim=DIM):
    v = [0.0] * dim
    v[axis] = 1.0
    return v
SAME = vec(0)
app.embeddings.embed = lambda texts: ([SAME, SAME, vec(1), vec(2)], "voyage")
app.embeddings.status = lambda: {"model": "voyage-3-lite"}
d = CLIENT.get("/api/diag/embeddings").get_json()
chk("ok is true", d["ok"] is True)
chk("the model is named", d["model"] == "voyage-3-lite")
chk("the width is reported", d["dim"] == DIM, str(d.get("dim")))
chk("the width is checked against the claims column", d["dim_matches_schema"] is True)
chk("the live threshold is reported", d["threshold"] == app.pipeline.group.THRESHOLD)
chk("identical claims merge", d["pairs"]["en|ar"]["merges"] is True,
    str(d["pairs"]["en|ar"]))
chk("identical claims are at distance 0", d["pairs"]["en|ar"]["distance"] == 0.0)
chk("an unrelated claim does not merge", d["pairs"]["en|control"]["merges"] is False,
    str(d["pairs"]["en|control"]))
chk("every pair is reported once", len(d["pairs"]) == 6, str(len(d["pairs"])))


print("\n=== a width the claims column cannot store is flagged, not hidden ===")
# public.claims.embedding is vector(512). A VOYAGE_MODEL change that alters the
# width would fail at the INSERT; the probe is the cheap place to see it.
app.embeddings.embed = lambda texts: ([vec(i, 1024) for i in range(4)], "voyage")
d = CLIENT.get("/api/diag/embeddings").get_json()
chk("the wrong width still returns ok", d["ok"] is True)
chk("but the mismatch is named", d["dim_matches_schema"] is False, str(d["dim"]))
restore()


print("\n=== the probe is an analyst diagnostic, not a public route ===")
was = app.IS_CONSOLE
app.IS_CONSOLE = False
chk("the public service does not expose it",
    CLIENT.get("/api/diag/embeddings").status_code == 404)
app.IS_CONSOLE = was


print("\n=== the fixture is the cross-language pair stage 4 exists for ===")
labels = [l for l, _ in app.PROBE_CLAIMS]
chk("an Arabic claim is in the fixture", "ar" in labels)
chk("a control that must not merge is in the fixture", "control" in labels)
chk("the Arabic text is Arabic script",
    any("؀" <= c <= "ۿ" for _, t in app.PROBE_CLAIMS for c in t))
chk("the probe stays small", len(app.PROBE_CLAIMS) <= 6, str(len(app.PROBE_CLAIMS)))

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
