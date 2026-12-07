#!/usr/bin/env python3
"""PER2 versioned API: 68 channels, no physical drive by default."""
import argparse,contextlib,ctypes,importlib.util,json,random,time,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("plctl_v2",ROOT/"plctl-v2.py")
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
base.PROFILES["periph"]=("firmware-periph","peripheral.bit.bin",0x50455231)
base.PROFILES["per2"]=("firmware-per2","peripheral_v2.bit.bin",0x50455232)
N=68
GROUPS=5
ALL=(1<<N)-1
MODES={"digital":1,"pwm":2}

class Rejected(RuntimeError):
 def __init__(self,code,op):
  self.code=code;super().__init__("PL rejected op %d status %d"%(op,code))

class Link:
 def __init__(self,mm):
  self.mm=mm;self.seq=self.rd(8)>>31
 def rd(self,off):
  return ctypes.c_uint32.from_buffer(self.mm,off).value
 def wr(self,off,val):
  ctypes.c_uint32.from_buffer(self.mm,off).value=val
 def req(self,op,ch=0,val=0):
  if not (1<=op<=15 and 0<=ch<128 and 0<=val<1<<20):raise ValueError("request range")
  self.seq^=1
  self.wr(0,(self.seq<<31)|(op<<27)|(ch<<20)|val)
  deadline=time.monotonic()+.2
  while time.monotonic()<deadline:
   r=self.rd(8)
   if r>>31==self.seq and ((r>>24)&15)==op:
    code=(r>>28)&7
    if code:raise Rejected(code,op)
    return r&0xffffff
  raise RuntimeError("ack timeout")
 def clear(self):
  self.wr(0,0)
  end=time.monotonic()+.2
  while time.monotonic()<end:
   if self.rd(8)==0:self.seq=0;return
  raise RuntimeError("clear timeout")
 def read_mask(self,field):
  return sum(self.req(8,g,field)<<(16*g) for g in range(GROUPS))
 def state(self):
  return {k:hex(self.read_mask(f)) for f,k in enumerate(("input","logical_output","running","physical_drive","staged","permit"))}
 def group_mask(self,op,mask):
  if not 0<=mask<=ALL:raise ValueError("mask range")
  for g in range(GROUPS):self.req(op,g,(mask>>(16*g))&65535)
 def config(self,ch,mode,period,high,ms):
  vals=(mode,period,high,ms)
  for op,v in enumerate(vals,1):self.req(op,ch,v)
  if tuple(self.req(9,ch,f) for f in range(4))!=vals:raise RuntimeError("config readback")
@contextlib.contextmanager
def link():
 if base.active_profile()!="per2":raise RuntimeError("PER2 firmware required")
 with base.mapped("ax7020-pl-command",True) as mm:yield Link(mm)
def validate(doc):
 if not isinstance(doc,dict) or set(doc)!={"schema","channels"} or type(doc["schema"]) is not int or doc["schema"]!=2:raise ValueError("schema 2 required")
 entries=doc["channels"]
 if not isinstance(entries,list) or not 1<=len(entries)<=N:raise ValueError("1..68 channels")
 seen=set();out=[]
 for e in entries:
  if not isinstance(e,dict) or not {"channel","mode","duration_ms"}<=set(e) or set(e)-{"channel","mode","duration_ms","period_us","high_us","drive"}:raise ValueError("channel schema")
  ch=e["channel"];mode=e["mode"];ms=e["duration_ms"]
  if type(ch)is not int or not 0<=ch<N or ch in seen or not isinstance(mode,str) or mode not in MODES or type(ms)is not int or not 1<=ms<=3000:raise ValueError("channel/mode/duration")
  seen.add(ch)
  period=e.get("period_us",1000);high=e.get("high_us",0);drive=e.get("drive",False)
  if type(period)is not int or type(high)is not int or not 20<=period<=20000 or not 0<=high<=period or type(drive)is not bool:raise ValueError("PWM/drive")
  if mode=="pwm" and not {"period_us","high_us"}<=set(e):raise ValueError("PWM requires period/high")
  out.append((ch,MODES[mode],period,high,ms,drive))
 return out
def run_plan(l,entries,physical=False):
 mask=sum(1<<e[0] for e in entries)
 permits=sum(1<<e[0] for e in entries if e[5])
 if permits and not physical:raise RuntimeError("physical drive requires explicit bench isolation")
 l.clear()
 try:
  for ch,mode,period,high,ms,_ in entries:l.config(ch,mode,period,high,ms)
  l.group_mask(5,mask);l.group_mask(11,permits)
  if l.read_mask(4)!=mask or l.read_mask(5)!=permits or l.read_mask(3):raise RuntimeError("staging mismatch")
  l.req(6);t=time.monotonic()
  deadline=t+max(e[4] for e in entries)/1000+.35
  observed=0
  while time.monotonic()<deadline:
   running=l.read_mask(2);drive=l.read_mask(3);logical=l.read_mask(1)
   observed|=running
   if running&~mask or logical&~mask or drive&~permits:raise RuntimeError("unrequested activation")
   if not running and not drive and not logical:
    print(json.dumps({"result":"PER2_PLAN_PASS","selected":hex(mask),"observed_running":hex(observed),"physical_permit":hex(permits),"elapsed_s":round(time.monotonic()-t,6)}),flush=True);return observed
   time.sleep(.001)
  raise RuntimeError("hardware lease exceeded")
 finally:l.clear()
def reject(l,op,ch,v,c):
 try:l.req(op,ch,v)
 except Rejected as e:
  if e.code==c:return
  raise
 raise RuntimeError("expected rejection absent")
def selftest(l):
 l.clear()
 try:
  reject(l,1,68,1,1);reject(l,1,127,1,1);reject(l,5,5,1,1);reject(l,5,4,16,1);reject(l,11,0,1,3);reject(l,6,0,0,1)
  r=random.Random(7020);t=time.monotonic()
  for i in range(10000):
   v=r.getrandbits(20)
   if l.req(10,i%N,v)!=(v^0xac39e):raise RuntimeError("echo mismatch")
  print(json.dumps({"result":"PER2_ECHO_PASS","transactions":10000,"errors":0,"seconds":time.monotonic()-t}),flush=True)
  for ch in range(N):
   l.config(ch,1,1000,0,300)
   l.req(5,ch//16,1<<(ch%16));l.req(6)
   if l.read_mask(2)!=1<<ch or l.read_mask(1)!=1<<ch or l.read_mask(3):raise RuntimeError("lane mismatch "+str(ch))
   l.req(7,ch//16,1<<(ch%16))
   if l.read_mask(2) or l.read_mask(3):raise RuntimeError("stop failure")
  print("PER2_INDEPENDENT_PASS channels=68 physical_drive=0",flush=True)
  if run_plan(l,[(c,1,1000,0,250+2*c,False) for c in range(N)])!=ALL:raise RuntimeError("not all observed")
  if run_plan(l,[(c,2,1000+100*c,200+c*10,300,False) for c in range(N)])!=ALL:raise RuntimeError("not all PWM observed")
  print("PER2_SELFTEST_PASS",flush=True)
 finally:l.clear()
def describe():
 pins=json.loads((ROOT/"pinmap-per2.json").read_text())
 pins.update({"profile":"per2","hardware_id":"0x50455232","modes":["input","digital","pwm"],"physical_drive_default":False,"max_duration_ms":3000,"period_us":[20,20000]})
 print(json.dumps(pins,indent=2))
def main():
 p=argparse.ArgumentParser()
 p.add_argument("command",choices=["describe","status","verify","load","switch","run","selftest","stop"])
 p.add_argument("--profile",choices=tuple(base.PROFILES),default="per2")
 p.add_argument("--plan");p.add_argument("--confirm-isolated",action="store_true")
 a=p.parse_args()
 if a.command=="describe":describe();return
 with base.lock():
  if a.command=="verify":base.verify(a.profile);print("FIRMWARE_HASH_PASS="+a.profile);return
  if a.command in ("load","switch"):base.program(a.profile,a.confirm_isolated,a.command=="switch");return
  if a.command=="status":
   base.status()
   if not base.OVERLAY.exists():return
   active=base.active_profile();print("PROFILE="+active)
   if active!="per2":return
  with link() as l:
   if a.command=="status":print(json.dumps(l.state()))
   elif a.command=="stop":l.clear();print("GLOBAL_STOP_PASS")
   elif a.command=="selftest":selftest(l)
   elif a.command=="run":
    if not a.plan:raise ValueError("--plan required")
    run_plan(l,validate(json.loads(Path(a.plan).read_text())),a.confirm_isolated)
if __name__=="__main__":
 try:main()
 except Exception as e:print("FAIL: "+str(e),file=sys.stderr);sys.exit(1)
