import sys, os, threading
sys.path.insert(0,".")
import costs as C
P=F=0
def chk(n,c,e=""):
    global P,F
    if c:P+=1;print(f"  PASS  {n}"+(f"  [{e}]" if e else ""))
    else:F+=1;print(f"  FAIL  {n}  {e}")

def fresh():
    C.reset_unattributed()
    return C.start()

print("\n=== prices ===")
chk("haiku 4.5 priced", C._price("claude-haiku-4-5")==(1.0,5.0))
chk("haiku 5.5 is a tenth of it", C._price("claude-haiku-5-5")==(0.10,0.50))
chk("a dated snapshot resolves to its family",
    C._price("claude-haiku-4-5-20251001")==(1.0,5.0),
    "a date suffix must not make a known model look unpriced")
chk("an unknown model is unpriced, not free", C._price("claude-made-up-9") is None)
os.environ["CLAUDE_PRICE_CLAUDE_MADE_UP_9_IN"]="3"
os.environ["CLAUDE_PRICE_CLAUDE_MADE_UP_9_OUT"]="15"
chk("a price can be overridden without a deploy",
    C._price("claude-made-up-9")==(3.0,15.0))
del os.environ["CLAUDE_PRICE_CLAUDE_MADE_UP_9_IN"]
del os.environ["CLAUDE_PRICE_CLAUDE_MADE_UP_9_OUT"]

print("\n=== Claude tokens are measured from the API's own usage block ===")
m,t=fresh()
C.claude("claude-haiku-4-5",{"input_tokens":112000,"output_tokens":90000})
s=m.snapshot()
chk("input counted", s["claude"]["input_tokens"]==112000)
chk("output counted", s["claude"]["output_tokens"]==90000)
chk("dollars computed", abs(s["claude"]["usd"]-0.562)<1e-6, str(s["claude"]["usd"]))
chk("declared measured", s["claude"]["tokens_measured"] is True)
chk("one call", s["claude"]["calls"]==1)
C.stop(t)

m,t=fresh()
C.claude("claude-haiku-5-5",{"input_tokens":112000,"output_tokens":90000})
s=m.snapshot(); C.stop(t)
chk("haiku 5.5 is ten times cheaper on the same corpus",
    abs(s["claude"]["usd"]-0.0562)<1e-6, str(s["claude"]["usd"]))

print("\n=== cache tokens bill at their own rates ===")
m,t=fresh()
C.claude("claude-haiku-4-5",{"input_tokens":0,"output_tokens":0,
                             "cache_read_input_tokens":1000000})
s=m.snapshot(); C.stop(t)
chk("a cache read is a tenth of input", abs(s["claude"]["usd"]-0.10)<1e-9, str(s["claude"]["usd"]))
m,t=fresh()
C.claude("claude-haiku-4-5",{"cache_creation_input_tokens":1000000})
s=m.snapshot(); C.stop(t)
chk("a cache write is 1.25x input", abs(s["claude"]["usd"]-1.25)<1e-9, str(s["claude"]["usd"]))
chk("cache tokens are in the input total", s["claude"]["input_tokens"]==1000000)

print("\n=== unknown is never zero ===")
m,t=fresh()
C.claude("claude-haiku-4-5",{"input_tokens":1000,"output_tokens":1000})
C.claude("claude-made-up-9",{"input_tokens":5000,"output_tokens":5000})
s=m.snapshot(); C.stop(t)
chk("the dollar total is WITHHELD, not partial", s["claude"]["usd"] is None,
    "a total missing one model's spend is worse than no total")
chk("the unpriced model is named", s["claude"]["unpriced_models"]==["claude-made-up-9"])
chk("its tokens are still counted", s["claude"]["input_tokens"]==6000)
chk("the report is marked incomplete", s["complete"] is False)

print("\n=== a failed call is still a call ===")
m,t=fresh()
C.claude("claude-haiku-4-5",None,failed=True)
s=m.snapshot(); C.stop(t)
chk("counted", s["claude"]["calls"]==1)
chk("and flagged as failed", s["claude"]["failed_calls"]==1)
chk("with no tokens billed", s["claude"]["input_tokens"]==0)
chk("zero dollars, not unpriced", s["claude"]["usd"]==0.0, str(s["claude"]["usd"]))

print("\n=== ScrapeBadger credits: table figures, labelled as estimates ===")
m,t=fresh()
C.scrapebadger("/twitter/tweets/advanced_search")
C.scrapebadger("/twitter/tweets/advanced_search")
C.scrapebadger("/google/light/search")
s=m.snapshot(); C.stop(t)
chk("x pages cost 21 each", s["vendor"]["by_vendor"]["scrapebadger"]["/twitter/tweets/advanced_search"]["credits"]==42)
chk("total across endpoints", s["vendor"]["credits"]==52, str(s["vendor"]["credits"]))
chk("3 paid calls", s["vendor"]["calls"]==3)
chk("declared an ESTIMATE", s["vendor"]["credits_estimated"] is True,
    "a table figure is not a measurement")

print("\n=== a response that reports its own credits beats the table ===")
m,t=fresh()
C.scrapebadger("/twitter/tweets/advanced_search",{"credits_used":7})
s=m.snapshot(); C.stop(t)
row=s["vendor"]["by_vendor"]["scrapebadger"]["/twitter/tweets/advanced_search"]
chk("the reported figure wins", row["credits"]==7, str(row["credits"]))
chk("and is marked measured", row["measured"] is True)
chk("so the total is not an estimate", s["vendor"]["credits_estimated"] is False)

print("\n=== an endpoint with no known price ===")
m,t=fresh()
C.scrapebadger("/some/new/endpoint")
s=m.snapshot(); C.stop(t)
chk("the credit total is withheld", s["vendor"]["credits"] is None,
    "a 0 would read as free")
chk("the endpoint is named", s["vendor"]["unmetered_endpoints"]==["scrapebadger/some/new/endpoint"])
chk("the call is still counted", s["vendor"]["calls"]==1)
chk("report incomplete", s["complete"] is False)

print("\n=== a call outside a metered request is visible, not lost ===")
C.reset_unattributed()
C.claude("claude-haiku-4-5",{"input_tokens":10})
C.scrapebadger("/twitter/tweets/advanced_search")
m,t=C.start()
s=m.snapshot(); C.stop(t)
chk("the orphan Claude call is counted", s["unattributed"]["claude_calls"]==1)
chk("the orphan vendor call is counted", s["unattributed"]["vendor_calls"]==1)
chk("and the report says it is not a sum", s["complete"] is False)
C.reset_unattributed()

print("\n=== two searches do not contaminate each other ===")
C.reset_unattributed()
m1,t1=C.start()
C.claude("claude-haiku-4-5",{"input_tokens":1000,"output_tokens":0})
C.stop(t1)
m2,t2=C.start()
C.claude("claude-haiku-4-5",{"input_tokens":9000,"output_tokens":0})
s2=m2.snapshot(); C.stop(t2)
chk("the second search sees only its own spend", s2["claude"]["input_tokens"]==9000)
chk("the first keeps its own", m1.snapshot()["claude"]["input_tokens"]==1000)

print("\n=== every worker thread records into the same meter ===")
C.reset_unattributed()
import contextvars
m,t=C.start()
def worker():
    for _ in range(50):
        C.claude("claude-haiku-4-5",{"input_tokens":1,"output_tokens":1})
        C.scrapebadger("/twitter/tweets/advanced_search")
ths=[threading.Thread(target=contextvars.copy_context().run,args=(worker,)) for _ in range(8)]
[th.start() for th in ths]; [th.join() for th in ths]
s=m.snapshot(); C.stop(t)
chk("no count is lost under concurrency", s["claude"]["calls"]==400, str(s["claude"]["calls"]))
chk("tokens add up exactly", s["claude"]["input_tokens"]==400)
chk("credits add up exactly", s["vendor"]["credits"]==400*21, str(s["vendor"]["credits"]))
chk("nothing fell through to unattributed", s["unattributed"]["claude_calls"]==0)

print("\n=== an empty search costs nothing, and says so plainly ===")
C.reset_unattributed()
m,t=C.start(); s=m.snapshot(); C.stop(t)
chk("zero dollars", s["claude"]["usd"]==0.0)
chk("zero credits", s["vendor"]["credits"]==0)
chk("and that IS complete", s["complete"] is True,
    "nothing spent is a real answer, unlike nothing measured")

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
