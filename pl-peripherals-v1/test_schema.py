#!/usr/bin/env python3
"""Host-side schema tests; no device or MMIO accesses."""
import importlib.util,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location("periphctl",Path(__file__).resolve().parent/"periphctl.py")
# The board loader is imported by periphctl; use a minimal mock only for schema tests.
import types
orig=importlib.util.spec_from_file_location
class Loader:
    def create_module(self,spec):return None
    def exec_module(self,m):m.PROFILES={}
def patched(name,location,*a,**k):
    if name=="plctl_v2":
        return importlib.util.spec_from_loader(name,Loader())
    return orig(name,location,*a,**k)
importlib.util.spec_from_file_location=patched
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
importlib.util.spec_from_file_location=orig
def plan(*entries):return {"schema":1,"channels":list(entries)}
def e(ch=0,mode="digital",ms=100,**kw):return dict(channel=ch,mode=mode,duration_ms=ms,**kw)
assert m.validate_plan(plan(e(),e(7,"pwm",3000,period_us=20,high_us=5)))==[(0,1,1000,0,100),(7,2,20,5,3000)]
bad=[{},{"schema":2,"channels":[e()]},plan(),plan(e(8)),plan(e(-1)),plan(e(),e()),plan(e(ms=0)),plan(e(ms=3001)),plan(e(ms=True)),plan(e(mode="off")),plan(e(mode="pwm")),plan(e(mode="pwm",period_us=19,high_us=1)),plan(e(mode="pwm",period_us=20,high_us=21)),plan(e(mode="pwm",period_us=20001,high_us=1)),plan(e(channel_alias=1)),plan(e(ch=True)),plan(e(mode="pwm",period_us=20,high_us=-1)),{"schema":True,"channels":[e()]}]
for b in bad:
    try:m.validate_plan(b)
    except ValueError:continue
    raise AssertionError("invalid plan accepted: "+str(b))
print("SCHEMA_TEST_PASS valid=1 invalid="+str(len(bad)))
