"""The two server pieces behind the New case page (Dec 2026):
/api/status's per-platform states and the lexicon-only /api/expand preview."""
import os, re, sys
os.environ["XTAG_ROLE"] = "console"
os.environ.pop("INSTAGRAM_ENABLED", None)
import app

P = F = 0
def chk(n, c, e=""):
    global P, F
    if c: P += 1; print(f"  PASS  {n}")
    else: F += 1; print(f"  FAIL  {n}  {e}")

print("\n=== the expansion preview ===")
x = app.expand_preview("Hezbollah drone footage over the Galilee")
chk("lexicon terms are matched", x["matched"] == ["hezbollah", "drone"], x["matched"])
chk("their translations are listed", "حزب الله" in x["ar"] and "پهپاد" in x["fa"] and "רחפן" in x["he"])
chk("words outside the lexicon are named as English-only", x["english_only"] == ["footage", "galilee"], x["english_only"])
chk("a lexicon match means no model fallback, as in expand_query", x["model_fallback"] is False)
y = app.expand_preview("desalination plant")
chk("no match: nothing translated, nothing English-only", not y["matched"] and not y["ar"] and not y["english_only"])
chk("no match: the fallback flag follows the model key", y["model_fallback"] == bool(app.ANTHROPIC_API_KEY))
chk("an empty query is empty", app.expand_preview("")["en"] == [] and app.expand_preview(None)["matched"] == [])
chk("a long query is capped", len(app.expand_preview("a" * 5000)["query"]) == 200)
z = app.expand_preview("IRGC")
chk("no duplicates when two terms share a translation", len(z["ar"]) == len(set(z["ar"])))

print("\n=== the lexicon itself ===")
bad = [(t, lg, v) for t, tr in app.QUERY_LEXICON.items() for lg, vs in tr.items() for v in vs if re.search(r"[A-Za-z]", v)]
chk("no Latin letters inside an Arabic, Farsi or Hebrew rendering", not bad, bad)

print("\n=== the routes ===")
c = app.app.test_client()
r = c.get("/api/expand?q=khamenei%20speech")
j = r.get_json() or {}
chk("/api/expand answers on the console", r.status_code == 200 and j.get("matched") == ["khamenei"], (r.status_code, j))
r = c.get("/api/status")
s = r.get_json() or {}
plat = s.get("platforms") or {}
chk("/api/status carries a state for every collector the page shows",
    set(plat) >= {"x", "reddit", "tiktok", "youtube", "bluesky", "mastodon", "hackernews", "instagram",
                  "gnews", "google", "gdelt", "telegram", "state_media", "podcasts", "academic"}, sorted(plat))
chk("every state is one the page knows", set(plat.values()) <= {"live", "off", "paused", "nologin"}, set(plat.values()))
chk("Instagram reads as paused while it is switched off in code", plat.get("instagram") == "paused")
chk("a collector without its key reads as off", plat.get("google") == ("live" if app.SERPAPI_KEY else "off"))
chk("the counts the ring draws are present", isinstance(s.get("telegram_channels"), int) and isinstance(s.get("state_media_feeds"), int))

print(f"\n{'=' * 46}\n  {P} passed, {F} failed\n{'=' * 46}")
sys.exit(1 if F else 0)
