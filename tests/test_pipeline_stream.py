import time, sys, json, os
os.environ.setdefault("XTAG_ROLE", "console")
import app
from datetime import datetime, timezone, timedelta
_RECENT = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ')
P=F=0
def chk(n,c,e=""):
    global P,F
    if c: P+=1; print(f"  PASS  {n}"+(f"  [{e}]" if e else ""))
    else: F+=1; print(f"  FAIL  {n}  {e}")

def doc(pid,i,t): return {"platform":pid,"title":t,"excerpt":t,
    "url":f"https://{pid}.ex/{i}","timestamp":_RECENT,"meta":{"likes":i}}
def mk(pid,n,txt,delay=0.1):
    def f(q):
        time.sleep(delay)
        return {"platform":pid,"results":[doc(pid,i,txt) for i in range(n)],"error":None}
    return f

app.API_PLATFORMS={"x":mk("x",12,"#covid1948 protest Tehran"),
                   "youtube":mk("youtube",12,"covid1948 explained")}
app.search_serpapi=lambda q:{}
app.gdelt.snapshot=lambda q,**kw:{"volume":{"n":5}}
app.BABELSTREET_API_KEY=""
app.ANTHROPIC_API_KEY=""
app.SEARCH_POOL_TIMEOUT=5
app.SSE_HEARTBEAT=0.2

SLOW=1.2
app.extract_narratives_v2=lambda o,q,**k:(time.sleep(SLOW),[{"label":"n"}])[1]
app.extract_entities=lambda o,q,**k:(time.sleep(SLOW),{"entities":[{"name":"E"}]})[1]
app.extract_real_world_events=lambda o,q,**k:(time.sleep(SLOW),[{"label":"protest"}])[1]

BLOCK={"enabled":True,"reading":{"items":24,"read":24,"failed":0,"skipped":0},
       "gate":{"items":24,"kept":20,"removed":4,"unread":0,"removed_by_reason":{}},
       "grouping":{"clusters":3,"reportable":1,"semantic":True},
       "claims":[],"claim_clusters":[],"narratives":[],"errors":[],
       "model":"m","prompt_version":"read_v1"}

print("\n=== with the flag OFF nothing changes ===")
app.PIPELINE_ENABLED=False
body=b"".join(app.app.test_client().get("/api/search/stream?q=offcase").response).decode()
chk("no pipeline event", "event: pipeline" not in body)
chk("phase1 and phase2 still sent",
    "event: phase1" in body and "event: phase2" in body)
d1=json.loads([l for l in body.split("\n") if l.startswith("data: ")][0][6:])
chk("pipeline is not named as pending", "pipeline" not in d1.get("pending",[]),
    str(d1.get("pending")))
chk("payload has no pipeline key", "pipeline" not in json.loads(
    [l for l in body.split("\n") if l.startswith("data: ")][-1][6:]))

print("\n=== with the flag ON claims arrive as their own event ===")
app.PIPELINE_ENABLED=True
calls={"n":0}
def fake_stages(platforms,q,window_days=None):
    calls["n"]+=1
    return dict(BLOCK, query=q)
app.run_pipeline_stages=fake_stages

arrivals=[]
t0=time.time()
resp=app.app.test_client().get("/api/search/stream?q=oncase")
for chunk in resp.response:
    arrivals.append((time.time()-t0, chunk.decode()))
body="".join(c for _,c in arrivals)
chk("stages ran once", calls["n"]==1, str(calls["n"]))
chk("a pipeline event is emitted", "event: pipeline" in body)
chk("all three events, in order",
    body.index("event: phase1") < body.index("event: pipeline") < body.index("event: phase2"))

t_pipe=[t for t,c in arrivals if "event: pipeline" in c]
t_p2=[t for t,c in arrivals if "event: phase2" in c]
chk("claims land measurably before the full payload",
    t_pipe and t_p2 and (t_p2[0]-t_pipe[0]) > SLOW,
    f"pipeline @{t_pipe[0]:.2f}s, phase2 @{t_p2[0]:.2f}s, gap {t_p2[0]-t_pipe[0]:.2f}s")

frames={}
for raw in body.split("\n\n"):
    if raw.startswith("event: "):
        name=raw.split("\n")[0][7:]
        frames[name]=json.loads(raw.split("data: ",1)[1])
chk("the pipeline frame carries the block",
    frames["pipeline"]["pipeline"]["reading"]["read"]==24)
chk("it is marked partial", frames["pipeline"]["partial"] is True)
chk("it carries its timings", "timings" in frames["pipeline"])
chk("phase1 names pipeline as pending",
    "pipeline" in frames["phase1"].get("pending",[]), str(frames["phase1"].get("pending")))
chk("phase2 still carries the block", frames["phase2"]["pipeline"]["gate"]["kept"]==20)
chk("phase2 is still complete", frames["phase2"]["partial"] is False)

print("\n=== a failure in the stages does not break the search ===")
def boom(platforms,q,window_days=None): raise RuntimeError("reader exploded")
app.run_pipeline_stages=boom
body=b"".join(app.app.test_client().get("/api/search/stream?q=boomcase").response).decode()
chk("phase2 still arrives", "event: phase2" in body)
chk("no error event", "event: error" not in body)
chk("the failure is reported in the payload", "reader exploded" in body)

print("\n=== a client that hangs up mid-stage does not take the search down ===")
app.run_pipeline_stages=fake_stages
def hostile(name,p): raise RuntimeError("client gone")
out=app._run_full_search("hangup", use_cache=False, on_stage=hostile)
chk("the search still completes", bool(out.get("platforms")))
chk("and the block is still in the payload", out["pipeline"]["gate"]["kept"]==20)

print("\n=== /api/search is unchanged by any of this ===")
out=app._run_full_search("plaincase", use_cache=False)
chk("no on_stage is fine", out["pipeline"]["reading"]["read"]==24)
app.PIPELINE_ENABLED=False
out=app._run_full_search("plainoff", use_cache=False)
chk("flag off leaves the payload alone", "pipeline" not in out)

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
