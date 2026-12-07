#!/usr/bin/env python3
"""MUT6 four-engine scheduler, default dry-run, explicit guarded output lease."""
import argparse,contextlib,json,sys,time
from pathlib import Path
import multictl as m
from protocols import Program,step,rate_div,spi,uart_tx,bits_to_bytes,decode_uart_tx_loop
ROOT=Path(__file__).resolve().parent
PROFILE="multi_parallel"
CAPTURE_PROFILE="multi_capture"
RING_PROFILE="multi_ring"
LIVE_PROFILE="multi_ring_live"
RING_PROFILES=(RING_PROFILE,LIVE_PROFILE)
RESULT={0:"idle",1:"complete",2:"timeout",3:"aborted",4:"nack_stop",5:"recovery_failed",6:"arbitration_lost"}

def backend():
 p=m.backend()
 p.base.PROFILES[PROFILE]=("firmware-multi-parallel","multiprotocol_parallel.bit.bin",0x4d555433)
 p.base.PROFILES[CAPTURE_PROFILE]=("firmware-multi-capture","multiprotocol_capture.bit.bin",0x4d555434)
 p.base.PROFILES[RING_PROFILE]=("firmware-multi-ring","multiprotocol_ring.bit.bin",0x4d555435)
 p.base.PROFILES[LIVE_PROFILE]=("firmware-multi-ring-live","multiprotocol_ring_live.bit.bin",0x4d555436)
 return p

@contextlib.contextmanager
def link(p):
 if p.base.active_profile() not in (PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):raise RuntimeError("MUT3/MUT4 required")
 with p.base.mapped("ax7020-pl-command",True) as mm:yield p.Link(mm)

def i2c_tagged(address,write=b"",read=0,hz=100000):
 if type(address)!=int or not 8<=address<=119 or type(read)!=int or not 0<=read<=12:raise ValueError("I2C address/read")
 write=bytes(write)
 if len(write)>12 or not(write or read):raise ValueError("I2C length")
 d=rate_div(hz,1000,400000);words=[];tags=[];ack=[];rd=[];sample_index=0
 def s(en,sample=False,wait=False,tag=0):
  nonlocal sample_index
  words.append(step(1,en,0,sample,wait));tags.append(tag)
  if sample:sample_index+=1
 def start():
  s(0,wait=True);s(2,wait=True);s(3)
 def bit(v,sample=False,tag=0):
  s(1|(0 if v else 2));s(0 if v else 2,sample,True,tag)
 def send(b):
  for i in range(7,-1,-1):
   v=(b>>i)&1;bit(v,bool(v),2 if v else 0)
  ack.append(sample_index);bit(1,True,1)
 start()
 if write:
  send(address<<1)
  for b in write:send(b)
 if read:
  if write:s(1);start()
  send((address<<1)|1)
  for j in range(read):
   for _ in range(8):rd.append(sample_index);bit(1,True)
   bit(0 if j<read-1 else 1)
 s(3);s(2,wait=True);s(0,wait=True)
 return Program(d,1,1,2,tuple(words)),tuple(tags),tuple(ack),tuple(rd)

def i2c_clear(hz=100000):
 d=rate_div(hz,1000,100000);w=[]
 for _ in range(9):w += [step(1,1),step(1,0,wait=True)]
 w += [step(1,3),step(1,2,wait=True),step(1,0,sample=True,wait=True)]
 return Program(d,1,1,2,tuple(w))

def upload(l,e,rec,pr,tags=None,physical=False):
 if not 0<=e<4:raise ValueError("engine")
 if tags is None:tags=[0]*len(pr.words)
 if len(tags)!=len(pr.words) or any(x not in (0,1,2) for x in tags):raise ValueError("tags")
 b=e*32
 l.req(14,b+2)
 for i,c in enumerate(m.route(rec)):l.req(12,b+i,c)
 l.req(12,b+4,pr.divider);l.req(12,b+5,pr.wait_mask|(pr.wait_value<<4));l.req(12,b+6,pr.mode|int(physical))
 for w,t in zip(pr.words,tags):l.req(13,b+t,w)
 if l.req(14,b+4)!=len(pr.words):raise RuntimeError("upload count")

def read_result(l,e,pr):
 b=e*32;r=l.req(14,b+1)
 if r&(1<<23):raise RuntimeError("engine busy")
 code=(r>>20)&7;n=r&1023
 if n>pr.sample_count or (code==1 and n!=pr.sample_count):raise RuntimeError("sample count")
 return code,[l.req(15,b,i) for i in range(n)]

def run_batch(l,jobs,gpio=(),drive_engines=0,gpio_drive=0,capture_fn=None):
 if not 0<=len(jobs)<=4 or not(jobs or gpio):raise ValueError("1..4 serial jobs or GPIO tasks")
 pins=set();gmask=0;allowed_drive=0
 if drive_engines&~((1<<len(jobs))-1):raise ValueError("engine mask")
 for e,(rec,pr,tags) in enumerate(jobs):
  r=set(rec["pins"].values())
  if drive_engines&(1<<e):
   for i,c in enumerate(m.route(rec)):
    if i!=2 and c<68:allowed_drive|=1<<c
  if r&pins:raise ValueError("batch pin overlap")
  pins|=r
 for ch,mode,period,high,ms in gpio:
  if ch in pins or gmask&(1<<ch):raise ValueError("GPIO/serial overlap")
  gmask|=1<<ch
 if gpio_drive&~gmask:raise ValueError("GPIO permit mask")
 allowed_drive|=gpio_drive
 l.clear()
 try:
  for e,(rec,pr,tags) in enumerate(jobs):
   physical=bool(drive_engines&(1<<e))
   if physical and rec["protocol"]=="i2c":
    mask=sum(1<<c for c in rec["pins"].values())
    if l.read_mask(0)&mask!=mask:raise RuntimeError("I2C bus not idle; use explicitly authorized bus-clear")
   upload(l,e,rec,pr,tags,physical)
  for ch,mode,period,high,ms in gpio:l.config(ch,mode,period,high,ms)
  if gmask:
   l.group_mask(5,gmask);l.group_mask(11,gpio_drive);l.req(6)
  mask=(1<<len(jobs))-1
  if mask:l.req(14,5,mask)
  start=time.monotonic();initial=l.req(14,6)
  gpio_initial=l.read_mask(2)
  seen=initial;observed_drive=0
  captured=capture_fn(l) if capture_fn is not None else None
  deadline=start+max(.5,max((g[4]/1000+.35 for g in gpio),default=0))
  while True:
   busy=l.req(14,6);seen|=busy
   actual=l.read_mask(3);observed_drive|=actual
   if actual&~allowed_drive:raise RuntimeError("unexpected physical drive")
   if not busy and not l.read_mask(2):break
   if time.monotonic()>deadline:raise RuntimeError("parallel transaction timeout")
   time.sleep(.0002)
  results=[read_result(l,e,pr) for e,(_,pr,_) in enumerate(jobs)]
  return {"initial_busy":initial,"observed_busy":seen,"gpio_initial":gpio_initial,"observed_drive":observed_drive,"results":results,"capture":captured,"elapsed_s":time.monotonic()-start}
 finally:l.clear()

def dummy(kind,pins):return {"protocol":kind,"pins":dict(zip(m.ROLES[kind],pins))}

def selftest(l):
 # Host-side ownership tests bypass registry ONLY for known isolated dry-run fixture.
 u=bytes.fromhex("1234567890abcdef");s=bytes(range(16));r=bytes.fromhex("aa55aa55aa55aa55")
 q,tag,ack,rd=i2c_tagged(0x50,b"\x10",2,1000)
 jobs=[(dummy("uart",[0,1]),uart_tx(u,1200),None),
       (dummy("spi",[2,3,4,5]),spi(s,4000,3),None),
       (dummy("i2c",[6,7]),q,tag),
       (dummy("rs485",[8,9,10]),uart_tx(r,2400,True),None)]
 out=run_batch(l,jobs,[(67,1,1000,0,200)])
 a,b,c,d=out["results"]
 if out["initial_busy"]!=15 or out["gpio_initial"]!=1<<67:raise RuntimeError("not simultaneous "+str(out["initial_busy"]))
 if a[0]!=1 or decode_uart_tx_loop(a[1])!=u or b[0]!=1 or bits_to_bytes(b[1])!=s or d[0]!=1 or decode_uart_tx_loop(d[1])!=r:raise RuntimeError("parallel payload mismatch")
 if c[0]!=4 or len(c[1])!=ack[0]+1 or not c[1][-1]&2:raise RuntimeError("I2C early abort mismatch")
 print(json.dumps({"result":"MUT3_PARALLEL_PASS","busy_mask":out["initial_busy"],"gpio_mask":hex(out["gpio_initial"]),"uart_bytes":len(u),"spi_bytes":len(s),"rs485_bytes":len(r),"i2c_status":RESULT[c[0]],"i2c_samples":len(c[1]),"elapsed_s":out["elapsed_s"]}),flush=True)
 l.clear()
 try:
  p=spi(b"\x12",10000)
  upload(l,0,dummy("spi",[0,1,2,3]),p);upload(l,1,dummy("spi",[2,4,5,6]),p)
  try:l.req(14,5,3)
  except RuntimeError:
   if l.req(14,6):raise RuntimeError("partial activation on conflict")
  else:raise RuntimeError("overlap not rejected")
  print("MUT3_HARDWARE_CONFLICT_REJECTED",flush=True)
 finally:l.clear()
 # Recovery waveform with no responder in dry mode returns released lines.
 pr=i2c_clear(10000)
 o=run_batch(l,[(dummy("i2c",[6,7]),pr,None)])
 code,samples=o["results"][0]
 if code!=1 or len(samples)!=1 or samples[0]&3!=3:raise RuntimeError("bus clear")
 print("MUT3_I2C_NINE_CLOCK_CLEAR_DRY_PASS",flush=True)

def boot_init(p,profile):
 # A boot loader must never replace an unexpected already-running design.
 # Service enablement is the operator's bench-only opt-in.
 p.base.verify(profile)
 allowed={p.base.OVERLAY}
 if profile in (CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):
  if profile==LIVE_PROFILE:import ringlivectl as dma
  elif profile==RING_PROFILE:import ringctl as dma
  else:import dma4ctl as dma
  allowed.add(dma.OVERLAY)
 if any(q not in allowed for q in p.base.REGIONS.iterdir()):raise RuntimeError("unexpected overlay; boot loader refused")
 if not p.base.OVERLAY.exists() and list(p.base.REGIONS.iterdir()):raise RuntimeError("DMA overlay without main overlay")
 if p.base.OVERLAY.exists():
  active=p.base.active_profile()
  if active!=profile:raise RuntimeError("different active profile; refusing boot-time replacement")
 else:p.base.program(profile,True,False)
 with p.base.mapped("ax7020-pl-command",True) as mm:
  l=p.Link(mm)
  if any(l.read_mask(k) for k in (1,2,3,4,5)):raise RuntimeError("unexpected active GPIO")
  if profile in (PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE) and l.req(14,6):raise RuntimeError("unexpected active engines")
  if profile=="multi_dma" and l.req(14,1)&(1<<23):raise RuntimeError("unexpected active bus")
  l.clear()
 if profile in (CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):
  if dma.OVERLAY.exists():
   if (dma.OVERLAY/"status").read_text().strip()!="applied" or not dma.MODULE.exists():raise RuntimeError("incomplete DMA attach")
   report=(dma.client()/"report").read_text().strip()
   if report.startswith(("POISONED","RING_RUNNING","RING_PERIOD")):raise RuntimeError("DMA not quiescent")
  else:dma.attach(p)
  if profile in RING_PROFILES:
   (dma.client()/"guard_disarm").write_text("1\n")
   if dma.guard()["allow"]:raise RuntimeError("guard is armed")
  print("PL_BOOT_DMA_READY",flush=True)
 print("PL_BOOT_SAFE_READY="+profile,flush=True)

def main():
 a=argparse.ArgumentParser()
 a.add_argument("command",choices=["inventory","list","allocate","release","xadc","verify","load","switch","status","selftest","gpio-selftest","stop","boot-init","batch","transfer","i2c-clear","read-input","capture","dma-attach","dma-status","dma-test","dma-capture","dma-detach","ring-test","ring-stream","ring-stop","ring-recover","guard-status"])
 a.add_argument("--value",type=int,choices=(0,1),default=1);a.add_argument("--physical",action="store_true");a.add_argument("--confirm-wiring",action="store_true");a.add_argument("--single-master",action="store_true");a.add_argument("--save",action="store_true");a.add_argument("--interval",type=int,default=100);a.add_argument("--data",default="");a.add_argument("--rate",type=int,default=100000);a.add_argument("--mode",type=int,default=0);a.add_argument("--address",type=lambda x:int(x,0),default=0x50);a.add_argument("--read",type=int,default=0);a.add_argument("--channel",type=int,default=0);a.add_argument("--duration",type=int,default=500);a.add_argument("--period",type=int,default=1000);a.add_argument("--high",type=int,default=250);a.add_argument("--receive",action="store_true");a.add_argument("--device");a.add_argument("--protocol",choices=tuple(m.ROLES));a.add_argument("--pins");a.add_argument("--size",type=int,default=4096);a.add_argument("--sample-rate",type=int,default=100);a.add_argument("--samples",type=int,default=100)
 a.add_argument("--profile",choices=list(backend().base.PROFILES),default=RING_PROFILE)
 a.add_argument("--periods",type=int,default=64);a.add_argument("--confirm-isolated",action="store_true");a.add_argument("--plan");a.add_argument("--capture-samples",type=int,default=0);a.add_argument("--capture-interval",type=int,default=10)
 args=a.parse_args();p=backend()
 if args.command=="inventory":
  with p.base.lock():
   d=m.inventory()
   active=p.base.active_profile() if p.base.OVERLAY.exists() else None
   pl=[x for x in d["dma_channels"] if "40400000.dma" in x["device"]]
   d.update({"profile":active,"serial_engines":4 if active in (PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE) else 1 if active=="multi_dma" else 0,"parallel_batch":"dry-run default; verified wiring required","capture":"SG cyclic ring with progress heartbeat" if active==LIVE_PROFILE else "SG cyclic ring (qualification session bounded)" if active==RING_PROFILE else "hardware timestamped bounded capture" if active==CAPTURE_PROFILE else "not available","pl_dma_channels":pl})
   d["capabilities"]["dma"]="PL DMA registered" if pl else "PL DMA not attached"
   d["capabilities"]["i2c"]="tagged ACK/STOP recovery; external electrical validation pending" if active in (PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE) else d["capabilities"]["i2c"]
   if active:
    with p.base.mapped("ax7020-pl-status") as st:d["hardware_id"]=hex(p.base.rd(st,0))
   if active in (CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):
    if active in RING_PROFILES:
     if active==LIVE_PROFILE:import ringlivectl as dma
     else:import ringctl as dma
     d["reserved_inputs"]=[66];d["quarantined_channels"]=sorted(set(d["quarantined_channels"])|{66})
    else:import dma4ctl as dma
    d["pl_dma_ready"]=dma.OVERLAY.exists() and dma.MODULE.exists() and len(pl)==2
    if active in RING_PROFILES and d["pl_dma_ready"]:
     d["guard"]=dma.guard()
     d["physical_output_api"]=active==LIVE_PROFILE and (dma.client()/"guard_arm").is_file()
     d["physical_output_note"]="external permit + explicit per-operation lease; no auto-arm; electrical commissioning pending"
   else:d["pl_dma_ready"]=None
   report=ROOT/"reports"/str(active)/"summary.json"
   if report.is_file():d["implementation_report"]=json.loads(report.read_text())
   print(json.dumps(d,indent=2))
  return
 if args.command=="xadc":print(json.dumps(m.xadc(),indent=2));return
 with p.base.lock():
  active_now=p.base.active_profile() if p.base.OVERLAY.exists() else None
  if active_now in RING_PROFILES:m.QUARANTINE.add(66)
  if args.physical:
   if args.command not in ("transfer","batch","i2c-clear"):raise ValueError("physical flag requires output task")
   if active_now!=LIVE_PROFILE:raise RuntimeError("guarded physical lease requires MUT6")
   if not args.confirm_wiring:raise RuntimeError("verified wiring confirmation required")
  reg=m.Registry(ROOT/"device-registry.json")
  if args.command in ("read-input","capture"):
   active=p.base.active_profile()
   if active not in ("multi_dma",PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):raise RuntimeError("MUT2/MUT3 required")
   with p.base.mapped("ax7020-pl-command",True) as mm:
    l=p.Link(mm)
    if args.command=="read-input":
     rec=reg.load().get(args.device)
     if not rec or rec["protocol"]!="gpio_in":raise ValueError("registered input device required")
     ch=rec["pins"]["in"];print(json.dumps({"device":args.device,"channel":ch,"value":(l.read_mask(0)>>ch)&1}));return
    if not 1<=args.sample_rate<=200 or not 1<=args.samples<=1000 or args.samples/args.sample_rate>10:raise ValueError("capture limits: 1..200 Hz, <=1000 samples and <=10 s")
    samples=[];start=time.monotonic_ns();period=1000000000//args.sample_rate
    for i in range(args.samples):
     target=start+i*period;delay=(target-time.monotonic_ns())/1e9
     if delay>0:time.sleep(delay)
     a=time.monotonic_ns();mask=l.read_mask(0);b=time.monotonic_ns()
     samples.append({"t_ns":a-start,"read_span_ns":b-a,"input_mask":hex(mask)})
    print(json.dumps({"kind":"non_atomic_gpio_snapshot","profile":active,"requested_hz":args.sample_rate,"samples":samples},separators=(",",":")))
    return
  if args.command=="list":print(json.dumps(reg.load(),indent=2));return
  if args.command=="allocate":
   if not args.device or not args.protocol:raise ValueError("device/protocol required")
   vals=None if args.pins is None else [int(x) for x in args.pins.split(",")]
   print(json.dumps(reg.allocate(args.device,args.protocol,vals)));return
  if args.command=="release":reg.release(args.device);print("RELEASED");return
  if args.command in ("ring-test","ring-stream","ring-stop","ring-recover","guard-status"):
   if active_now==LIVE_PROFILE:import ringlivectl as d
   elif active_now==RING_PROFILE:import ringctl as d
   else:raise RuntimeError("MUT5/MUT6 required")
   if args.command=="guard-status":print(json.dumps(d.guard()));return
   if d.guard()["allow"]:raise RuntimeError("guard armed; disarm first")
   if args.command=="ring-test":d.ring_test(args.periods,args.interval);return
   if args.command=="ring-stream":d.ring_stream(args.periods,args.interval,args.save);return
   if args.command=="ring-stop":
    (d.client()/"ring_stop").write_text("1\n");print((d.client()/"report").read_text().strip());return
   with p.base.mapped("ax7020-pl-command",True) as mm:
    l=p.Link(mm)
    if l.req(14,6) or any(l.read_mask(k) for k in (1,2,3,4,5)):raise RuntimeError("PL not idle")
   d.detach(p);d.attach(p);d.test(p,4096);print("RING_RECOVERY_PASS");return
  if args.command.startswith("dma-"):
   active=p.base.active_profile()
   if active==LIVE_PROFILE:import ringlivectl as d
   elif active==RING_PROFILE:import ringctl as d
   elif active==CAPTURE_PROFILE:import dma4ctl as d
   elif active==PROFILE:import dma3ctl as d
   else:raise RuntimeError("MUT3/MUT4 DMA required")
   if args.command=="dma-attach":d.attach(p)
   elif args.command=="dma-test":d.test(p,args.size)
   elif args.command=="dma-capture":
    if active not in (CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):raise RuntimeError("MUT4/MUT5 required")
    d.capture(p,args.samples,args.interval,args.save)
   elif args.command=="dma-detach":d.detach(p)
   else:d.status()
   return
  if args.command=="verify":p.base.verify(args.profile);print("FIRMWARE_HASH_PASS");return
  if args.command in ("load","switch"):
   if args.profile in RING_PROFILES and any(66 in rec["pins"].values() for rec in reg.load().values()):raise RuntimeError("CH66 reserved for guard; release device first")
   p.base.program(args.profile,args.confirm_isolated,args.command=="switch");return
  if args.command=="boot-init":
   if args.profile not in ("multi_dma",PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):raise ValueError("unsafe boot profile")
   boot_init(p,args.profile);return
  if args.command=="status":
   p.base.status()
   if not p.base.OVERLAY.exists():return
   active=p.base.active_profile();print("PROFILE="+active)
   if active not in (PROFILE,CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):return
  def output_context(l):
   if not args.physical:return contextlib.nullcontext(lambda:None)
   import ringlivectl as dma
   from outputlease import lease
   return lease(dma.client(),l)
  with link(p) as l, output_context(l) as guard_check:
   if args.command=="status":print(json.dumps(l.state()));print("ENGINES_BUSY="+hex(l.req(14,6)))
   elif args.command=="selftest":selftest(l)
   elif args.command=="gpio-selftest":p.selftest(l)
   elif args.command=="stop":
    if active_now in RING_PROFILES:
     if active_now==LIVE_PROFILE:import ringlivectl as dma
     else:import ringctl as dma
     if dma.OVERLAY.exists():(dma.client()/"guard_disarm").write_text("1\n")
    l.clear();print("GLOBAL_STOP_PASS")
   elif args.command in ("transfer","i2c-clear"):
    rec=reg.load().get(args.device)
    if not rec:raise ValueError("device not allocated")
    if args.physical and not args.confirm_wiring:raise RuntimeError("verified wiring confirmation required")
    if args.command=="i2c-clear" or rec["protocol"]=="i2c":
     if rec["protocol"]!="i2c":raise ValueError("I2C device required")
     if args.physical and not args.single_master:raise RuntimeError("single-master confirmation required")
     if args.command=="i2c-clear":
      pr=i2c_clear(args.rate);tags=None;ack=rd=()
     else:pr,tags,ack,rd=i2c_tagged(args.address,bytes.fromhex(args.data),args.read,args.rate)
     if args.command=="i2c-clear":
      l.clear()
      try:
       upload(l,0,rec,pr,tags,args.physical);l.req(14,0)
       deadline=time.monotonic()+.35
       while l.req(14,6):
        if time.monotonic()>deadline:raise RuntimeError("clear timeout")
        time.sleep(.0002)
       code,samples=read_result(l,0,pr)
      finally:l.clear()
      if code!=1 or not samples or samples[-1]&3!=3:raise RuntimeError("bus clear failed; lines not released")
      print(json.dumps({"status":"bus_clear_complete","physical":args.physical}))
     else:
      o=run_batch(l,[(rec,pr,tags)],drive_engines=int(args.physical));code,samples=o["results"][0]
      print(json.dumps({"status":RESULT[code],"physical":args.physical,"ack":[not bool(samples[i]&2) for i in ack if i<len(samples)],"rx":bits_to_bytes([samples[i] for i in rd],1).hex() if code==1 else None}))
    elif rec["protocol"] in ("gpio","pwm"):
     if not 1<=args.duration<=3000 or not 20<=args.period<=20000 or not 0<=args.high<=args.period:raise ValueError("GPIO/PWM range")
     ch=rec["pins"]["out"];kind=rec["protocol"]
     if args.physical and args.duration<20:raise ValueError("physical GPIO/PWM requires >=20 ms for readback")
     mode=1 if kind=="gpio" and args.value==1 else 2
     high=(0 if kind=="gpio" and args.value==0 else args.high)
     o=run_batch(l,[],[(ch,mode,args.period,high,args.duration)],gpio_drive=(1<<ch) if args.physical else 0)
     guard_check()
     if args.physical and not o["observed_drive"]&(1<<ch):raise RuntimeError("output drive not observed")
     print(json.dumps({"status":"bounded task finished","physical":args.physical,"channel":ch,"value":args.value if kind=="gpio" else None,"observed_drive":hex(o["observed_drive"])}))
    else:
     result=m.transfer(p,l,rec,args);guard_check();print(json.dumps(result))
   elif args.command=="batch":
    if not args.plan:raise ValueError("plan required")
    doc=json.loads(Path(args.plan).read_text())
    jobs,gpio,eng,gd=compile_batch(doc,reg.load(),args.physical and args.confirm_wiring,args.single_master)
    cap=None
    if args.capture_samples:
     if p.base.active_profile() not in (CAPTURE_PROFILE,RING_PROFILE,LIVE_PROFILE):raise RuntimeError("MUT4/MUT5 required for concurrent capture")
     if p.base.active_profile()==LIVE_PROFILE:import ringlivectl as d
     elif p.base.active_profile()==RING_PROFILE:import ringctl as d
     else:import dma4ctl as d
     if not d.OVERLAY.exists():raise RuntimeError("attach DMA before batch capture")
     if not 1<=args.capture_samples<=65535 or not 8<=args.capture_interval<=32767 or args.capture_samples*args.capture_interval>50000000:raise ValueError("capture range")
     dev=d.client()
     if (dev/"report").read_text().startswith("POISONED"):raise RuntimeError("poisoned DMA")
     cap=lambda l:d.capture(p,args.capture_samples,args.capture_interval,args.save,False,lambda:{"engines_busy_after":l.req(14,6),"gpio_running_after":hex(l.read_mask(2))},prepared=dev)
    o=run_batch(l,jobs,gpio,eng,gd,cap)
    guard_check()
    if gd & ~o["observed_drive"]:raise RuntimeError("requested GPIO drive not observed")
    o["results"]=[{"status":RESULT[c],"samples":s} for c,s in o["results"]]
    print(json.dumps(o))

def compile_batch(doc,devices,allow_physical=False,single_master=False):
 if not isinstance(doc,dict) or set(doc)!={"schema","tasks","gpio"} or type(doc["schema"])!=int or doc["schema"]!=1:raise ValueError("schema 1")
 if not isinstance(doc["tasks"],list) or not 0<=len(doc["tasks"])<=4 or not isinstance(doc["gpio"],list) or not(doc["tasks"] or doc["gpio"]):raise ValueError("task count")
 jobs=[];gpio=[];used=set();drive_engines=0;gpio_drive=0
 for x in doc["tasks"]:
  if not isinstance(x,dict) or not {"device","data","rate"}<=set(x) or set(x)-{"device","data","rate","mode","address","read","drive"}:raise ValueError("serial task schema")
  key=x["device"]
  if not isinstance(key,str) or key not in devices or key in used:raise ValueError("device missing/repeated")
  used.add(key);rec=devices[key];kind=rec["protocol"];data=bytes.fromhex(x["data"]);rate=x["rate"];tags=None
  if kind=="spi":pr=spi(data,rate,x.get("mode",0))
  elif kind in ("uart","rs485"):pr=uart_tx(data,rate,kind=="rs485")
  elif kind=="i2c":pr,tags,_,_=i2c_tagged(x.get("address",0x50),data,x.get("read",0),rate)
  else:raise ValueError("batch supports SPI/UART/RS485/I2C; adapter transactions remain separate")
  drive=x.get("drive",False)
  if type(drive)!=bool or (drive and not allow_physical) or (drive and kind=="i2c" and not single_master):raise ValueError("physical authorization")
  if drive:drive_engines|=1<<len(jobs)
  jobs.append((rec,pr,tags))
 for x in doc["gpio"]:
  if not isinstance(x,dict) or not {"device","duration_ms"}<=set(x) or set(x)-{"device","duration_ms","period_us","high_us","drive","value"}:raise ValueError("GPIO schema")
  key=x["device"]
  if not isinstance(key,str) or key not in devices or key in used:raise ValueError("device missing/repeated")
  used.add(key);rec=devices[key];kind=rec["protocol"]
  if kind not in ("gpio","pwm"):raise ValueError("GPIO type")
  ms=x["duration_ms"];period=x.get("period_us",1000);high=x.get("high_us",250)
  if any(type(z)!=int for z in (ms,period,high)) or not 1<=ms<=3000 or not 20<=period<=20000 or not 0<=high<=period:raise ValueError("GPIO parameter")
  drive=x.get("drive",False)
  if type(drive)!=bool or (drive and not allow_physical):raise ValueError("physical authorization")
  value=x.get("value",1)
  if type(value)!=int or value not in (0,1) or ("value" in x and kind!="gpio"):raise ValueError("GPIO value")
  if drive and ms<20:raise ValueError("physical GPIO/PWM requires >=20 ms")
  if drive:gpio_drive|=1<<rec["pins"]["out"]
  gpio.append((rec["pins"]["out"],1 if kind=="gpio" and value else 2,period,0 if kind=="gpio" and not value else high,ms))
 return jobs,gpio,drive_engines,gpio_drive

if __name__=="__main__":
 try:main()
 except Exception as e:print("FAIL: "+str(e),file=sys.stderr);sys.exit(1)
