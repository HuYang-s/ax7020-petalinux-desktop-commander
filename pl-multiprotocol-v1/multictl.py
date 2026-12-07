#!/usr/bin/env python3
"""Unified MUT1 device registry, pin ownership, bounded transaction dispatch."""
import argparse,contextlib,importlib.util,json,os,sys,time,tempfile
from pathlib import Path
from protocols import spi,uart_tx,uart_rx,decode_uart_tx_loop,decode_uart_rx,bits_to_bytes,i2c,decode_i2c,mcp3208_command,mcp3208_decode,MCP2515
ROOT=Path(__file__).resolve().parent
N=68
QUARANTINE={35,37,51,54}
ROLES={"gpio_in":("in",),"gpio":("out",),"pwm":("out",),
       "uart":("tx","rx"),"spi":("sck","mosi","miso","cs"),
       "i2c":("scl","sda"),"rs485":("tx","rx","de"),
       "can":("sck","mosi","miso","cs"),"adc":("sck","mosi","miso","cs")}
CATALOG={
 "gpio_in":"PL synchronized input","gpio":"PL bounded digital output","pwm":"PL bounded PWM",
 "uart":"PL bounded 8N1 TX or single-byte RX","spi":"PL controller modes 0..3",
 "i2c":"PL open-drain waveform / ACK capture; external transfer blocked pending bus validation",
 "rs485":"PL UART with DE; requires 3.3 V-compatible differential transceiver",
 "can":"MCP2515 SPI adapter, isolated controller loopback only; requires CAN controller + transceiver",
 "adc":"MCP3208 SPI adapter; requires external ADC and reference",
 "xadc":"PS IIO internal voltage/temperature",
 "dma":"MUT2 AXI DMA via bounded Linux DMAengine loopback client"}
def backend():
 s=importlib.util.spec_from_file_location("per2",ROOT/"periphctl-v2.py")
 p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
 p.base.PROFILES["multi"]=("firmware-multi","multiprotocol.bit.bin",0x4d555431)
 p.base.PROFILES["multi_dma"]=("firmware-multi-dma","multiprotocol_dma.bit.bin",0x4d555432)
 return p

class Registry:
 def __init__(self,path):self.path=Path(path)
 def load(self):
  if not self.path.exists():return {}
  d=json.loads(self.path.read_text())
  if set(d)!={"schema","devices"} or type(d["schema"]) is not int or d["schema"]!=1 or not isinstance(d["devices"],dict):
   raise ValueError("invalid registry")
  owners=set()
  for key,rec in d["devices"].items():
   self.validate(key,rec,owners);owners.update(rec["pins"].values())
  return d["devices"]
 @staticmethod
 def validate(key,rec,owners):
  import re
  if not isinstance(key,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,31}",key):raise ValueError("device identifier")
  if not isinstance(rec,dict) or set(rec)!={"protocol","pins"} or not isinstance(rec["protocol"],str) or rec["protocol"] not in ROLES:raise ValueError("protocol")
  pins=rec["pins"]
  if not isinstance(pins,dict) or set(pins)!=set(ROLES[rec["protocol"]]):raise ValueError("pin roles")
  vals=list(pins.values())
  if any(type(v)is not int or not 0<=v<N or v in QUARANTINE or v in owners for v in vals) or len(set(vals))!=len(vals):raise ValueError("pin conflict, quarantine or range")
 def save(self,devices):
  # Atomic replace, mode 0600. All CLI registry operations use the shared PL lock.
  fd,tmp=tempfile.mkstemp(prefix=".registry-",dir=self.path.parent)
  try:
   with os.fdopen(fd,"w") as f:
    json.dump({"schema":1,"devices":devices},f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
   os.replace(tmp,self.path)
  finally:
   if os.path.exists(tmp):os.unlink(tmp)
 def allocate(self,key,protocol,values=None):
  devices=self.load()
  if key in devices or protocol not in ROLES:raise ValueError("device exists or protocol unsupported")
  used={v for d in devices.values() for v in d["pins"].values()}
  roles=ROLES[protocol]
  if values is None:values=[v for v in range(N) if v not in used|QUARANTINE][:len(roles)]
  if len(values)!=len(roles):raise ValueError("insufficient pins / wrong count")
  rec={"protocol":protocol,"pins":dict(zip(roles,values))}
  self.validate(key,rec,used);devices[key]=rec;self.save(devices);return rec
 def release(self,key):
  devices=self.load()
  if key not in devices:raise ValueError("unknown device")
  del devices[key];self.save(devices)

@contextlib.contextmanager
def link(p):
 if p.base.active_profile() not in ("multi","multi_dma"):raise RuntimeError("MUT1 firmware required")
 with p.base.mapped("ax7020-pl-command",True) as mm:yield p.Link(mm)

def route(rec):
 r=rec["pins"];kind=rec["protocol"]
 if kind in ("spi","can","adc"):return [r[x] for x in ("sck","mosi","miso","cs")]
 if kind in ("uart","rs485"):return [127,r["tx"],r["rx"],r.get("de",127)]
 if kind=="i2c":return [r["scl"],r["sda"],127,127]
 raise ValueError("no serial route")

def execute(l,rec,program,physical=False):
 l.clear()
 try:
  for i,c in enumerate(route(rec)):l.req(12,i,c)
  l.req(12,4,program.divider);l.req(12,5,program.wait_mask|(program.wait_value<<4))
  l.req(12,6,program.mode|int(physical))
  for w in program.words:l.req(13,0,w)
  if l.req(14,4)!=len(program.words):raise RuntimeError("program length mismatch")
  l.req(14,0,0)
  deadline=time.monotonic()+.35
  while time.monotonic()<deadline:
   status=l.req(14,1)
   if not(status&(1<<23)):
    result=(status>>20)&7;n=status&1023
    if result!=1:raise RuntimeError("PL transaction fault "+str(result))
    if n!=program.sample_count:raise RuntimeError("sample count mismatch")
    return [l.req(15,0,i) for i in range(n)]
   time.sleep(.0002)
  raise RuntimeError("transaction timeout")
 finally:l.clear()

def xadc():
 root=Path("/sys/bus/iio/devices")
 dev=[p for p in root.glob("iio:device*") if (p/"name").read_text().strip()=="xadc"]
 if len(dev)!=1:raise RuntimeError("XADC not uniquely available")
 p=dev[0];result={}
 for f in sorted(p.glob("in_*_raw")):
  stem=f.name[:-4];scale=p/(stem+"_scale");offset=p/(stem+"_offset")
  if not scale.exists():continue
  raw=int(f.read_text());sc=float(scale.read_text());off=float(offset.read_text()) if offset.exists() else 0
  result[stem]={"raw":raw,"value":round((raw+off)*sc/1000,6),"unit":"degC" if stem.startswith("in_temp") else "V"}
 return result

def inventory():
 return {"capabilities":CATALOG,"quarantined_channels":sorted(QUARANTINE),
         "native_i2c":[p.name for p in Path("/sys/class/i2c-adapter").glob("i2c-*")],
         "native_spi":[p.name for p in Path("/sys/class/spi_master").glob("spi*")],
         "can_interfaces":[p.name for p in Path("/sys/class/net").glob("can*")],
         "dma_channels":[{"name":p.name,"device":str((p/"device").resolve())} for p in Path("/sys/class/dma").glob("dma*chan*")]}
def test(l):
 payload=bytes(range(16))
 dummy=lambda proto,pins:{"protocol":proto,"pins":dict(zip(ROLES[proto],pins))}
 for mode in range(4):
  r=execute(l,dummy("spi",[0,1,2,3]),spi(payload,100000,mode))
  if bits_to_bytes(r)!=payload:raise RuntimeError("SPI mode %d loopback mismatch"%mode)
 print("SPI_DRY_LOOPBACK_PASS modes=4 bytes=64",flush=True)
 for kind in ("uart","rs485"):
  rec=dummy(kind,[4,5] if kind=="uart" else [4,5,6])
  r=execute(l,rec,uart_tx(payload,115200,kind=="rs485"))
  if decode_uart_tx_loop(r)!=payload:raise RuntimeError("UART frame mismatch")
  print(kind.upper()+"_DRY_FRAME_PASS bytes=16",flush=True)
 pr,ack,indices=i2c(0x50,b"\x10",2)
 s=execute(l,dummy("i2c",[7,8]),pr)
 if not all(s[i]&2 for i in ack):raise RuntimeError("I2C released SDA should NACK in dry-run")
 try:decode_i2c(s,ack,indices)
 except RuntimeError:print("I2C_DRY_TIMING_NACK_PASS ack_slots="+str(len(ack)),flush=True)
 else:raise RuntimeError("I2C NACK not rejected")
 # Actual PL serial transport tested; this is not an ADC or CAN controller response.
 cmd=mcp3208_command(7)
 if bits_to_bytes(execute(l,dummy("adc",[9,10,11,12]),spi(cmd)))!=cmd:raise RuntimeError("ADC transport")
 if bits_to_bytes(execute(l,dummy("can",[13,14,15,16]),spi(b"\x03\x0e\x00")))!=b"\x03\x0e\x00":raise RuntimeError("CAN transport")
 print("ADC_CAN_SPI_TRANSPORT_DRY_PASS",flush=True)
 l.clear();print("MUT1_BUS_SELFTEST_PASS",flush=True)

def transfer(p,l,rec,args):
 kind=rec["protocol"];payload=bytes.fromhex(args.data)
 physical=args.physical
 if physical and not args.confirm_wiring:raise RuntimeError("physical operation requires verified external wiring")
 if kind=="gpio_in":
  if physical:raise ValueError("input read needs no output permit")
  c=rec["pins"]["in"];return {"value":(l.read_mask(0)>>c)&1}
 if kind in ("gpio","pwm"):
  if not 1<=args.duration<=3000 or not 20<=args.period<=20000 or not 0<=args.high<=args.period:raise ValueError("GPIO/PWM range")
  c=rec["pins"]["out"]
  p.run_plan(l,[(c,1 if kind=="gpio" else 2,args.period,args.high,args.duration,physical)],physical)
  return {"status":"bounded task finished","physical":physical}
 if kind=="spi":
  r=bits_to_bytes(execute(l,rec,spi(payload,args.rate,args.mode),physical))
  return {"rx":r.hex(),"virtual_loopback":not physical}
 if kind in ("uart","rs485"):
  if args.receive:
   if not physical:raise RuntimeError("asynchronous external receive requires real input")
   return {"rx":decode_uart_rx(execute(l,rec,uart_rx(args.rate),True)).hex()}
  s=execute(l,rec,uart_tx(payload,args.rate,kind=="rs485"),physical)
  return {"sent":payload.hex(),"virtual_loopback":None if physical else decode_uart_tx_loop(s).hex()}
 if kind=="i2c":
  if physical:raise RuntimeError("external I2C blocked pending ACK/abort and electrical validation")
  program,ack,ix=i2c(args.address,payload,args.read,args.rate)
  s=execute(l,rec,program,False)
  return {"dry_run":True,"ack":[not bool(s[i]&2) for i in ack],"read_samples":len(ix)}
 if kind=="adc":
  if not physical:raise RuntimeError("ADC conversion requires actual MCP3208; use test for SPI transport")
  cmd=mcp3208_command(args.channel)
  rx=bits_to_bytes(execute(l,rec,spi(cmd,args.rate),True))
  return {"raw_12bit":mcp3208_decode(rx),"channel":args.channel}
 if kind=="can":
  if not physical:raise RuntimeError("CAN controller loopback requires actual MCP2515; use test for SPI transport")
  return MCP2515(lambda d:bits_to_bytes(execute(l,rec,spi(d,args.rate),True))).loopback(args.address,payload)
 raise ValueError("unsupported protocol")

def main():
 a=argparse.ArgumentParser()
 a.add_argument("command",choices=["inventory","list","allocate","release","status","verify","load","switch","selftest","transfer","stop","xadc","dma-attach","dma-status","dma-test","dma-detach"])
 a.add_argument("--size",type=int,default=4096);a.add_argument("--device");a.add_argument("--protocol",choices=tuple(ROLES));a.add_argument("--pins")
 a.add_argument("--profile",default="multi",choices=["v1","v2","periph","per2","multi","multi_dma"])
 a.add_argument("--data",default="");a.add_argument("--rate",type=int,default=100000);a.add_argument("--mode",type=int,default=0)
 a.add_argument("--address",type=lambda s:int(s,0),default=0x50);a.add_argument("--read",type=int,default=0);a.add_argument("--channel",type=int,default=0)
 a.add_argument("--duration",type=int,default=500);a.add_argument("--period",type=int,default=1000);a.add_argument("--high",type=int,default=250)
 a.add_argument("--physical",action="store_true");a.add_argument("--confirm-wiring",action="store_true");a.add_argument("--confirm-isolated",action="store_true");a.add_argument("--receive",action="store_true")
 args=a.parse_args()
 if args.command=="inventory":print(json.dumps(inventory(),indent=2));return
 if args.command=="xadc":print(json.dumps(xadc(),indent=2));return
 p=backend();reg=Registry(ROOT/"device-registry.json")
 with p.base.lock():
  if args.command.startswith("dma-"):
   import dmactl
   if args.command=="dma-attach":dmactl.attach(p)
   elif args.command=="dma-status":dmactl.status()
   elif args.command=="dma-test":dmactl.test(p,args.size)
   else:dmactl.detach(p)
   return
  if args.command=="list":print(json.dumps(reg.load(),indent=2));return
  if args.command=="allocate":
   if not args.device or not args.protocol:raise ValueError("device and protocol required")
   values=None if args.pins is None else [int(x) for x in args.pins.split(",")]
   print(json.dumps(reg.allocate(args.device,args.protocol,values)));return
  if args.command=="release":reg.release(args.device);print("RELEASED");return
  if args.command=="verify":p.base.verify(args.profile);print("FIRMWARE_HASH_PASS");return
  if args.command in ("load","switch"):p.base.program(args.profile,args.confirm_isolated,args.command=="switch");return
  if args.command=="status":
   p.base.status()
   if not p.base.OVERLAY.exists():return
   active=p.base.active_profile();print("PROFILE="+active)
   if active not in ("multi","multi_dma"):return
  with link(p) as l:
   if args.command=="status":print(json.dumps(l.state()));print("BUS_STATUS="+hex(l.req(14,1)))
   elif args.command=="stop":l.clear();print("GLOBAL_STOP_PASS")
   elif args.command=="selftest":test(l)
   elif args.command=="transfer":
    dev=reg.load().get(args.device)
    if not dev:raise ValueError("device not allocated")
    print(json.dumps(transfer(p,l,dev,args)))
if __name__=="__main__":
 try:main()
 except Exception as e:print("FAIL: "+str(e),file=sys.stderr);sys.exit(1)
