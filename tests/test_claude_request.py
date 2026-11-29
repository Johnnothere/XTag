import sys, os, json, types
os.environ.setdefault("XTAG_ROLE", "console")
sys.path.insert(0, ".")
import app
P=F=0
def chk(n,c,e=""):
    global P,F
    if c:P+=1;print(f"  PASS  {n}"+(f"  [{e}]" if e else ""))
    else:F+=1;print(f"  FAIL  {n}  {e}")

# Capture the exact JSON body sent to Anthropic. The body is the contract with
# the API, and nothing else in the suite asserts its shape.
class R:
    def __init__(self, payload=None, code=200):
        self._p = payload or {"content":[{"type":"text","text":"ok"}],
                              "usage":{"input_tokens":10,"output_tokens":5}}
        self.status_code=code; self.text=""; self.headers={}
    def json(self): return self._p

sent=[]
def fake_post(url, headers=None, json=None, timeout=None):
    sent.append(json); return R()

_orig_requests = app.requests
app.requests = types.SimpleNamespace(post=fake_post, request=None)
app.ANTHROPIC_API_KEY = "test-key"

def call(model, max_tokens=900, thinking_env=None):
    sent.clear()
    old_model, old_env = app.CLAUDE_MODEL, os.environ.get("CLAUDE_THINKING")
    app.CLAUDE_MODEL = model
    if thinking_env is None: os.environ.pop("CLAUDE_THINKING", None)
    else: os.environ["CLAUDE_THINKING"] = thinking_env
    try:
        app._claude_call("prompt", max_tokens)
        return sent[0] if sent else None
    finally:
        app.CLAUDE_MODEL = old_model
        os.environ.pop("CLAUDE_THINKING", None)
        if old_env is not None: os.environ["CLAUDE_THINKING"] = old_env

print("\n=== the body is model, max_tokens, messages ===")
b = call("claude-haiku-4-5", 2400)
chk("model sent", b["model"]=="claude-haiku-4-5")
chk("max_tokens sent", b["max_tokens"]==2400)
chk("one user message", b["messages"]==[{"role":"user","content":"prompt"}])
chk("no temperature/top_p", "temperature" not in b and "top_p" not in b,
    "a 2026-10-21 API version 400s on those")

print("\n=== Haiku 4.5: thinking is left out ===")
chk("no thinking field", "thinking" not in b,
    "4.5 does no thinking unless asked; a disable risks a 400 on it")
chk("no budget_tokens either", "budget_tokens" not in json.dumps(b))

print("\n=== Haiku 5.5: thinking is explicitly disabled ===")
# 5.5 runs ADAPTIVE THINKING BY DEFAULT. Left alone it spends part of every
# budget below on reasoning — and one call here has only 300 tokens to spend.
b = call("claude-haiku-5-5", 5000)
chk("thinking disabled", b.get("thinking")=={"type":"disabled"}, str(b.get("thinking")))
chk("no budget_tokens (400 on 5.5)", "budget_tokens" not in json.dumps(b))
chk("the rest of the body is unchanged",
    b["model"]=="claude-haiku-5-5" and b["max_tokens"]==5000)

b = call("claude-haiku-5-5", 300)
chk("the 300-token call is protected too", b.get("thinking")=={"type":"disabled"},
    "thinking alone could consume the whole budget and return nothing")

print("\n=== a model that rejects the disable does NOT get it ===")
for m in ("claude-sonnet-5-5", "claude-opus-5-5"):
    b = call(m, 2400)
    chk(f"{m} sends no thinking field", "thinking" not in b,
        "both 400 on {'type':'disabled'} — needs its own change, not a silent 400")

print("\n=== the override ===")
chk("CLAUDE_THINKING=omit leaves it out on 5.5",
    "thinking" not in call("claude-haiku-5-5", 900, "omit"))
chk("CLAUDE_THINKING=disabled forces it on 4.5",
    call("claude-haiku-4-5", 900, "disabled").get("thinking")=={"type":"disabled"})
chk("an unknown value falls back to auto",
    call("claude-haiku-5-5", 900, "wat").get("thinking")=={"type":"disabled"})

print("\n=== a dated snapshot of 5.5 is still covered ===")
chk("prefix match, not equality",
    call("claude-haiku-5-5-20260401", 900).get("thinking")=={"type":"disabled"})

print("\n=== usage is recorded off the reply ===")
import costs
costs.reset_unattributed()
m,t = costs.start()
call("claude-haiku-5-5", 900)
s = m.snapshot(); costs.stop(t)
chk("tokens measured", s["claude"]["input_tokens"]==10 and s["claude"]["output_tokens"]==5,
    str((s["claude"]["input_tokens"], s["claude"]["output_tokens"])))
chk("priced on 5.5", s["claude"]["usd"] is not None)

app.requests = _orig_requests
print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
