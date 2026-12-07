import tempfile
from pathlib import Path
import parallelctl as c
import multictl as m
from protocols import *
p,t,a,r=c.i2c_tagged(0x50,b"\x10",2,10000)
assert len(p.words)==len(t) and len(a)==3 and len(r)==16
assert sum(x==1 for x in t)==3 and sum(x==2 for x in t)>0
assert all(p.words[i]&(1<<18) for i,x in enumerate(t) if x)
q=c.i2c_clear()
assert len(q.words)==21 and q.sample_count==1
with tempfile.TemporaryDirectory() as d:
 reg=m.Registry(Path(d)/"devices.json")
 for name,proto in [('a','uart'),('b','spi'),('c','i2c'),('d','rs485'),('e','pwm')]:reg.allocate(name,proto)
 doc={"schema":1,"tasks":[{"device":"a","data":"1234","rate":1200},{"device":"b","data":"aabb","rate":4000},{"device":"c","data":"10","rate":10000,"address":80,"read":2},{"device":"d","data":"abcd","rate":2400}],"gpio":[{"device":"e","duration_ms":200}]}
 jobs,gpio,e,g=c.compile_batch(doc,reg.load());assert len(jobs)==4 and len(gpio)==1 and e==g==0
 doc["tasks"][0]["drive"]=True
 try:c.compile_batch(doc,reg.load())
 except ValueError:pass
 else:raise AssertionError("unsafe schema")
 jobs,gpio,e,g=c.compile_batch(doc,reg.load(),True);assert e==1 and g==0
 print("MUT3_COMPILER_REGISTRY_PASS tasks=4 gpio=1 tagged_i2c=PASS")
