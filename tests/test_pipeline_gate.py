import sys
sys.path.insert(0, ".")
from pipeline import gate as G
P=F=0
def chk(n,c,e=""):
    global P,F
    if c:P+=1;print(f"  PASS  {n}"+(f"  [{e}]" if e else ""))
    else:F+=1;print(f"  FAIL  {n}  {e}")

def doc(i, author=None, ts=None):
    return {"id":f"d{i}","author":author or f"a{i}","timestamp":ts,"platform":"x"}
def reading(t="original_claim", err=None):
    return {"item_type":t,"stance":"critical","techniques":[],"hook":None,
            "call_to_action":None,"audience":None,"read_error":err}
def claim(i, text="Hezbollah is rearming", author=None):
    return {"item_id":f"d{i}","text":text,"author":author or f"a{i}",
            "actor":None,"action":None,"target":None,"lang":"en"}

print("\n=== it removes what carries nothing ===")
docs=[doc(0),doc(1),doc(2)]
rd={"d0":reading("original_claim"),"d1":reading("irrelevant"),"d2":reading("commentary")}
out=G.run(docs,rd,[claim(0),claim(2,"a different assertion entirely")])
v=out["verdicts"]
chk("a claim is kept", v["d0"]["verdict"]=="keep")
chk("an irrelevant item is removed", v["d1"]["verdict"]=="remove")
chk("with a reason", "irrelevant" in v["d1"]["reason"], v["d1"]["reason"])
chk("commentary is kept", v["d2"]["verdict"]=="keep")
chk("counts add up", out["stats"]["kept"]==2 and out["stats"]["removed"]==1,
    str(out["stats"]))
chk("removals are reported by reason", len(out["stats"]["removed_by_reason"])==1,
    str(out["stats"]["removed_by_reason"]))

print("\n=== a share is removed only when it adds nothing ===")
docs=[doc(0),doc(1)]
rd={"d0":reading("share"),"d1":reading("share")}
out=G.run(docs,rd,[claim(1,"the sharer adds this")])
chk("bare share removed", out["verdicts"]["d0"]["verdict"]=="remove")
chk("reason names it", "share" in out["verdicts"]["d0"]["reason"])
chk("a share that adds a claim is kept", out["verdicts"]["d1"]["verdict"]=="keep")

print("\n=== the same account saying the same thing twice ===")
docs=[doc(0,author="amp",ts="2026-11-01"),doc(1,author="amp",ts="2026-11-02"),
      doc(2,author="other",ts="2026-11-03")]
rd={k:reading() for k in ("d0","d1","d2")}
cl=[claim(0,"Hezbollah is rearming",author="amp"),
    claim(1,"Hezbollah  is REARMING!!",author="amp"),
    claim(2,"Hezbollah is rearming",author="other")]
out=G.run(docs,rd,cl)
chk("the first is kept", out["verdicts"]["d0"]["verdict"]=="keep")
chk("the repeat from the same account is removed", out["verdicts"]["d1"]["verdict"]=="remove")
chk("punctuation and case do not save it", "already counted" in out["verdicts"]["d1"]["reason"])
chk("the SAME claim from another account is kept", out["verdicts"]["d2"]["verdict"]=="keep",
    "a second author is corroboration, not noise")

print("\n=== the earliest item keeps the claim, whatever the input order ===")
docs=[doc(1,author="amp",ts="2026-11-05"),doc(0,author="amp",ts="2026-11-01")]
rd={"d0":reading(),"d1":reading()}
cl=[claim(0,"same claim",author="amp"),claim(1,"same claim",author="amp")]
out=G.run(docs,rd,cl)
chk("oldest survives regardless of ordering", out["verdicts"]["d0"]["verdict"]=="keep")
chk("the later duplicate goes", out["verdicts"]["d1"]["verdict"]=="remove")

print("\n=== duplicate matching is unicode-aware ===")
docs=[doc(0,author="amp",ts="1"),doc(1,author="amp",ts="2")]
rd={"d0":reading(),"d1":reading()}
ar="حزب الله يعيد التسلح"
out=G.run(docs,rd,[claim(0,ar,author="amp"),claim(1,ar+" !!",author="amp")])
chk("an Arabic repeat is caught too", out["verdicts"]["d1"]["verdict"]=="remove")

print("\n=== unread is not the same as removed ===")
docs=[doc(0),doc(1),doc(2)]
rd={"d0":reading(err="no reply from Claude"),"d1":reading(t=None),"d2":reading()}
out=G.run(docs,rd,[claim(2)])
chk("a read failure is 'unread'", out["verdicts"]["d0"]["verdict"]=="unread")
chk("a null item_type is 'unread'", out["verdicts"]["d1"]["verdict"]=="unread")
chk("never 'remove'", out["verdicts"]["d0"]["verdict"]!="remove")
chk("unread is counted separately", out["stats"]["unread"]==2, str(out["stats"]))
chk("and is NOT folded into removed", out["stats"]["removed"]==0)
chk("a missing reading is unread, not keep",
    G.run([doc(9)],{},[])["verdicts"]["d9"]["verdict"]=="unread")

print("\n=== nothing is deleted ===")
docs=[doc(i) for i in range(4)]
rd={"d0":reading("irrelevant"),"d1":reading("irrelevant"),
    "d2":reading(),"d3":reading(err="x")}
out=G.run(docs,rd,[claim(2)])
chk("every document still has a verdict", len(out["verdicts"])==4)
chk("the total is unchanged", out["stats"]["items"]==4)
chk("kept + removed + unread == items",
    out["stats"]["kept"]+out["stats"]["removed"]+out["stats"]["unread"]==4)

print("\n=== kept_claims feeds stage 4 only what survived ===")
docs=[doc(0),doc(1)]
rd={"d0":reading(),"d1":reading("irrelevant")}
cl=[claim(0,"kept assertion"),claim(1,"removed assertion")]
out=G.run(docs,rd,cl)
kept=G.kept_claims(cl,out["verdicts"])
chk("only surviving claims pass on", len(kept)==1 and kept[0]["text"]=="kept assertion")
chk("the removed claim still exists in the data", len(cl)==2)

print("\n=== empty input ===")
out=G.run([],{},[])
chk("no documents is not an error", out["stats"]["items"]==0 and out["verdicts"]=={})

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
