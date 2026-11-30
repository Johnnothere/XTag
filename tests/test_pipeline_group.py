import sys, json
sys.path.insert(0, ".")
from pipeline import group as GR
P=F=0
def chk(n,c,e=""):
    global P,F
    if c:P+=1;print(f"  PASS  {n}"+(f"  [{e}]" if e else ""))
    else:F+=1;print(f"  FAIL  {n}  {e}")

def claim(text, author="a", item="i", ts=None, lang="en"):
    return {"item_id":item,"text":text,"author":author,"timestamp":ts,
            "lang":lang,"actor":None,"action":None,"target":None}

def cosine(a,b):
    num=sum(x*y for x,y in zip(a,b))
    na=sum(x*x for x in a)**.5; nb=sum(y*y for y in b)**.5
    return 0.0 if not na or not nb else num/(na*nb)

def embedder(table):
    """Vectors by exact text, so a test states semantic identity directly."""
    def embed(texts):
        return [table[t] for t in texts], "fake"
    return embed

def parse(t, ctx=""):
    try: return json.loads(t)
    except Exception: return None
def caller(payload):
    def call(prompt, max_tokens, timeout=None): return json.dumps(payload)
    return call

print("\n=== the Arabic and English acceptance test ===")
# The master plan's criterion: an Arabic and an English post making the same
# claim must land in one cluster. Vectors are stubbed — the real embedding
# backend is tested in test_embeddings.py; what is under test here is that
# this stage groups on MEANING and not on characters.
EN="Hezbollah is rearming through Syria"
AR="حزب الله يعيد التسلح عبر سوريا"
OTHER="The ceasefire is holding in the south"
vec={EN:[1.0,0.0,0.0], AR:[0.98,0.05,0.0], OTHER:[0.0,1.0,0.0]}
claims=[claim(EN,author="en1"),claim(AR,author="ar1"),claim(OTHER,author="x1")]
out=GR.run(claims,embed=embedder(vec),cosine=cosine,min_claims=1,min_authors=1,
           call=caller([]),parse=parse)
cl=out["clusters"]
chk("two clusters, not three", len(cl)==2, str([c["claim_count"] for c in cl]))
same=[c for c in cl if c["claim_count"]==2]
chk("the Arabic and English claims are one cluster", len(same)==1)
chk("counted as two authors", same and same[0]["author_count"]==2)
chk("the unrelated claim stays apart", any(c["claim_count"]==1 for c in cl))
chk("semantic mode is declared", out["stats"]["semantic"] is True)
chk("and names its backend", out["stats"]["backend"]=="fake")

print("\n=== a distant claim is not merged ===")
vec2={EN:[1.0,0,0], OTHER:[0.0,1.0,0]}
out=GR.run([claim(EN),claim(OTHER)],embed=embedder(vec2),cosine=cosine,
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("orthogonal claims stay separate", len(out["clusters"])==2)

print("\n=== without an embeddings key it degrades loudly ===")
out=GR.run([claim(EN,author="en1"),claim(AR,author="ar1")],
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("it still runs", out["stats"]["clusters"]==2)
chk("but says it is not semantic", out["stats"]["semantic"] is False)
chk("names the missing key", "VOYAGE_API_KEY" in (out["stats"]["note"] or ""),
    str(out["stats"]["note"]))
chk("and says what that costs", "two languages" in (out["stats"]["note"] or ""))
out=GR.run([claim(EN,author="a"),claim(EN+"!",author="b")],
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("identical text still groups lexically", out["stats"]["clusters"]==1)

def angry(texts): raise RuntimeError("voyage 500")
out=GR.run([claim(EN)],embed=angry,cosine=cosine,min_claims=1,min_authors=1,
           call=caller([]),parse=parse)
chk("an embeddings failure does not raise", out["stats"]["clusters"]==1)
chk("it is reported", any("voyage 500" in e for e in out["errors"]), str(out["errors"]))
chk("and the run is marked non-semantic", out["stats"]["semantic"] is False)

# The live failure mode: embeddings.embed() NEVER raises, it returns
# (None, "voyage:failed"). The first version of group.py landed in the same
# branch as an unconfigured deployment and told the analyst to set a key that
# was already set — on 29 Nov the real cause was a 429 for want of a payment
# method on the Voyage account.
print("\n=== a configured backend that fails is not an absent one ===")
def quiet_fail(texts): return None, "voyage:failed"
def why(): return {"backend":"voyage","message":"voyage HTTP 429: no payment method"}
out=GR.run([claim(EN,author="en1"),claim(AR,author="ar1")],
           embed=quiet_fail,cosine=cosine,embed_error=why,
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
note=out["stats"]["note"] or ""
chk("it still clusters lexically", out["stats"]["clusters"]==2)
chk("non-semantic, and the backend name is kept",
    out["stats"]["semantic"] is False and out["stats"]["backend"]=="voyage:failed")
chk("the note does NOT tell them to set the key they already set",
    "VOYAGE_API_KEY" not in note, note)
chk("it names the backend as configured", "voyage is configured" in note, note)
chk("and carries the real reason", "429" in note, note)
chk("and says what the fallback costs", "two languages" in note)
chk("a configured failure is an error, not just a note",
    any("429" in e for e in out["errors"]), str(out["errors"]))

out=GR.run([claim(EN,author="en1"),claim(AR,author="ar1")],
           embed=quiet_fail,cosine=cosine,
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("with no reason available it still says the call failed",
    "voyage is configured but the call failed" in (out["stats"]["note"] or ""),
    out["stats"]["note"])

def boom_error(): raise RuntimeError("accessor exploded")
out=GR.run([claim(EN)],embed=quiet_fail,cosine=cosine,embed_error=boom_error,
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("a broken error accessor cannot break the stage",
    out["stats"]["semantic"] is False and out["stats"]["clusters"]==1)

print("\n=== the note is readable, not a vendor's JSON body ===")
# stats["note"] renders in the claims block, which is client-facing, and the
# plan's rule is that client-facing views never show raw internals. This is
# verbatim what production produced on 29 Nov — note the severed JSON string.
LIVE = ('voyage HTTP 429: {"detail":"You have not yet added your payment '
        'method in the billing page and will have reduced rate limits of 3 '
        'RPM and 10K TPM. To unlock our standard rate li')
out=GR.run([claim(EN,author="en1"),claim(AR,author="ar1")],
           embed=quiet_fail,cosine=cosine,
           embed_error=lambda: {"message": LIVE},
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
note=out["stats"]["note"] or ""
chk("no JSON punctuation reaches the reader",
    '{' not in note and '"detail"' not in note, note)
chk("the status is kept", "429" in note, note)
chk("and the actionable cause is kept", "payment method" in note, note)
chk("the vendor's advice to the account owner is dropped",
    "To unlock" not in note, note)
chk("the severed tail is gone", "rate li —" not in note, note)
chk("the fallback cost is still stated", "two languages" in note, note)
chk("errors[] keeps the untouched text, since it is never rendered",
    any("To unlock" in e or '{"detail"' in e for e in out["errors"]),
    str(out["errors"]))

chk("a parseable body is read properly",
    GR._short_reason('voyage HTTP 500: {"detail": "upstream exploded"}')
    == "voyage HTTP 500 — upstream exploded",
    GR._short_reason('voyage HTTP 500: {"detail": "upstream exploded"}'))
chk("a body with no recognised field keeps the status",
    GR._short_reason('voyage HTTP 503: {"oops": "x"}') == "voyage HTTP 503",
    GR._short_reason('voyage HTTP 503: {"oops": "x"}'))
chk("a plain message passes through", GR._short_reason("connection reset")
    == "connection reset")
chk("nothing in, nothing out", GR._short_reason(None) is None
    and GR._short_reason("") is None)
chk("a very long single clause is capped",
    len(GR._short_reason("x " * 200)) <= 151,
    str(len(GR._short_reason("x " * 200))))

print("\n=== an absent backend is still reported as absent ===")
out=GR.run([claim(EN,author="en1"),claim(AR,author="ar1")],
           min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("the key advice is kept for the unconfigured case",
    "VOYAGE_API_KEY" in (out["stats"]["note"] or ""))
chk("and it is NOT filed as a fault",
    not any("semantic clustering unavailable" in e for e in out["errors"]),
    str(out["errors"]))

print("\n=== first_seen_at is the earliest item we hold ===")
vec3={EN:[1.0,0,0]}
cs=[claim(EN,author="b",ts="2026-11-09"),claim(EN,author="a",ts="2026-11-02")]
out=GR.run(cs,embed=embedder(vec3),cosine=cosine,min_claims=1,min_authors=1,
           call=caller([]),parse=parse)
chk("earliest timestamp wins", out["clusters"][0]["first_seen_at"]=="2026-11-02")
chk("a cluster with no timestamps says None, not now()",
    GR.run([claim(EN)],min_claims=1,min_authors=1,call=caller([]),
           parse=parse)["clusters"][0]["first_seen_at"] is None)

print("\n=== the reporting floor: 8 claims from 3 authors ===")
big=[claim(EN,author=f"a{i%3}",item=f"i{i}") for i in range(8)]
out=GR.run(big,min_claims=8,min_authors=3,call=caller([]),parse=parse)
chk("8 claims from 3 authors is reportable", out["clusters"][0]["reportable"] is True,
    str((out["clusters"][0]["claim_count"], out["clusters"][0]["author_count"])))
small=[claim(EN,author=f"a{i}",item=f"i{i}") for i in range(4)]
out=GR.run(small,min_claims=8,min_authors=3,call=caller([]),parse=parse)
c=out["clusters"][0]
chk("below the floor is not reportable", c["reportable"] is False)
chk("but it is still stored", out["stats"]["clusters"]==1)
chk("with the reason and the numbers", "4 claims from 4 authors" in (c["floor_reason"] or ""),
    c["floor_reason"])
chk("reportable count is separate", out["stats"]["reportable"]==0)
many_claims_one_author=[claim(EN,author="solo",item=f"i{i}") for i in range(12)]
out=GR.run(many_claims_one_author,min_claims=8,min_authors=3,call=caller([]),parse=parse)
chk("volume from one account does not reach the floor",
    out["clusters"][0]["reportable"] is False, "a single amplifier is not corroboration")

print("\n=== the canonical label is something somebody said ===")
cs=[claim(EN,author="a",item="i1"),claim(EN,author="b",item="i2"),
    claim("Hezbollah rearms via Syria",author="c",item="i3")]
out=GR.run(cs,embed=embedder({EN:[1.0,0,0],"Hezbollah rearms via Syria":[0.99,0.01,0]}),
           cosine=cosine,min_claims=1,min_authors=1,call=caller([]),parse=parse)
chk("the most common wording is the label", out["clusters"][0]["canonical_text"]==EN)
chk("it is a real claim from the cluster",
    out["clusters"][0]["canonical_text"] in [c["text"] for c in cs])

print("\n=== narratives ===")
cs=[claim(EN,author=f"a{i%3}",item=f"i{i}") for i in range(8)]
cs+=[claim(OTHER,author=f"b{i%3}",item=f"j{i}") for i in range(8)]
emb=embedder({EN:[1.0,0,0],OTHER:[0.0,1.0,0]})
narr=[{"frame":"Hezbollah is rearming in violation of the ceasefire",
       "purpose":"justify renewed strikes","clusters":[0],"is_counter":False},
      {"frame":"The ceasefire is holding","purpose":"resist escalation",
       "clusters":[1],"is_counter":True}]
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3,
           call=caller(narr),parse=parse)
chk("narratives are built", len(out["narratives"])==2, str(len(out["narratives"])))
chk("a counter-narrative keeps its own flag",
    sum(1 for n in out["narratives"] if n["is_counter"])==1)
chk("it is filed separately, not merged",
    out["narratives"][0]["clusters"]!=out["narratives"][1]["clusters"])

print("\n=== a narrative citing evidence that does not exist is dropped ===")
bad=[{"frame":"invented","purpose":"x","clusters":[99]},
     {"frame":"real","purpose":"y","clusters":[0]}]
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3,
           call=caller(bad),parse=parse)
chk("the invented cluster number is refused", len(out["narratives"])==1)
chk("the valid narrative survives", out["narratives"][0]["frame"]=="real")
dupe=[{"frame":"first","clusters":[0]},{"frame":"second","clusters":[0]}]
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3,
           call=caller(dupe),parse=parse)
chk("a cluster is not claimed twice", len(out["narratives"])==1)
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3,
           call=caller([{"frame":"","clusters":[0]}]),parse=parse)
chk("an empty frame is dropped", out["narratives"]==[])

print("\n=== narratives degrade without breaking clustering ===")
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3)
chk("clusters still built with no Claude", out["stats"]["clusters"]==2)
chk("narratives empty, with a reason",
    out["narratives"]==[] and any("no Claude" in e for e in out["errors"]),
    str(out["errors"]))
def dead(p,m,timeout=None): return None
out=GR.run(cs,embed=emb,cosine=cosine,min_claims=8,min_authors=3,call=dead,parse=parse)
chk("a dead call is reported, not raised", any("not a JSON array" in e for e in out["errors"]))
out=GR.run(small,min_claims=8,min_authors=3,call=caller(narr),parse=parse)
chk("nothing above the floor -> says so, builds none",
    out["narratives"]==[] and any("reporting floor" in e for e in out["errors"]))

print("\n=== empty input ===")
out=GR.run([])
chk("no claims is not an error", out["stats"]["claims"]==0 and out["clusters"]==[])

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
