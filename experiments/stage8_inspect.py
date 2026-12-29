"""Inspect selected year-replay inputs, model calls and committed operations offline."""
import sys,sqlite3,json,zlib
from stage8 import OUT
from yisheng.engine import POLICY
def inspect_turn(n):
    db=sqlite3.connect(f"file:{(OUT/'year.db').as_posix()}?mode=ro",uri=True)
    record=db.execute("select day,user,answer,trace from runs where n=?",(n,)).fetchone()
    db.close()
    if not record:raise SystemExit("尚无该轮")
    day,user,answer,trace=record
    trace=json.loads(zlib.decompress(trace))
    ctx=trace["context"].copy()
    results=ctx.pop("tools",[])
    print(n,day,user)
    print("system",POLICY)
    for i,call in enumerate(trace["calls"]):
        print("input",json.dumps(ctx,ensure_ascii=False,indent=2))
        print("output",json.dumps(call,ensure_ascii=False,indent=2))
        if i<len(results):ctx.setdefault("tools",[]).append(results[i])
    print("committed",json.dumps(trace["delta"],ensure_ascii=False,indent=2))
    if "review" in trace:print("review",json.dumps(trace["review"],ensure_ascii=False,indent=2))
    print("answer",answer)
if __name__=="__main__":
    for n in sys.argv[1:]:inspect_turn(int(n))
