"""Fixed, network-free Compute tasks for local and server agents."""

COUNT_PROGRAM = """import json,sys
from collections import Counter
kind,text=json.load(sys.stdin)
if kind=="stats":
    result=dict(words=len(text.split()),characters=len(text),lines=len(text.splitlines()),unique=len(set(text.lower().split())))
elif kind=="lengths":
    result=Counter(str(min(32,len(w))) for w in text.split())
elif kind in ("relu_0","relu_1"):
    x,y,z=map(int,text.split())
    score=2*max(0,x+2*y-z)+max(0,-x+y+2*z) if kind=="relu_0" else max(0,2*x-y+z)+3*max(0,y-3*z)
    result={"value":score}
else:
    result=Counter(text.lower().replace('.','').split())
print(json.dumps(result))
"""
