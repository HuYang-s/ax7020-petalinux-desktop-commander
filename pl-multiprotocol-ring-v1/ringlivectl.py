#!/usr/bin/env python3
"""AX7020 dedicated DMA overlay/client, bounded kernel-owned buffers."""
from pathlib import Path
import hashlib,json,subprocess,time
ROOT=Path(__file__).resolve().parent
FW=ROOT/"firmware-multi-ring-live"
OVERLAYS=Path("/sys/kernel/config/device-tree/overlays")
OVERLAY=OVERLAYS/"ax7020-dma-ring"
REGION=Path("/sys/firmware/devicetree/base/fpga-full")
PLATFORM=Path("/sys/bus/platform/devices")
MODULE=Path("/sys/module/ax7020_dma_ring")

def verify():
 m=json.loads((FW/"dma-manifest.json").read_text())
 if set(m["sha256"])!={"dma.dts","ax7020_dma_ring.ko"}:raise RuntimeError("DMA manifest schema")
 for n,h in m["sha256"].items():
  if hashlib.sha256((FW/n).read_bytes()).hexdigest()!=h:raise RuntimeError("DMA hash mismatch "+n)

def device(node):
 expected=REGION/node
 candidates=[p for p in PLATFORM.iterdir() if (p/"of_node").exists() and (p/"of_node").resolve()==expected.resolve()]
 if len(candidates)!=1:raise RuntimeError("missing/ambiguous DMA device "+node)
 return candidates[0]

def client():
 p=device("ax7020-dma-ring@41220000")
 if not (p/"driver").exists() or (p/"driver").resolve().name!="ax7020_dma_ring":raise RuntimeError("DMA client not bound")
 if (p/"of_node/reg").read_bytes()!=bytes.fromhex("41220000000100004123000000010000"):raise RuntimeError("capture control address mismatch")
 if not (p/"report").exists():raise RuntimeError("DMA report absent")
 return p

def attach(p):
 if p.base.active_profile()!="multi_ring_live":raise RuntimeError("load MUT6 first")
 p.base.verify("multi_ring_live");verify()
 if set(OVERLAYS.iterdir())!={p.base.OVERLAY} or MODULE.exists():raise RuntimeError("unexpected overlay/module; inspect")
 if any((REGION/n).exists() for n in ("dma@40400000","ax7020-dma-ring@41220000")):raise RuntimeError("residual DMA nodes")
 for k in ("#address-cells","#size-cells"):
  if (REGION/k).read_bytes()!=b"\0\0\0\1":raise RuntimeError("region cells")
 out=FW/"dma.dtbo"
 from dt_context import compile_overlay
 blob=compile_overlay(FW/"dma.dts",REGION,out)
 OVERLAY.mkdir()
 try:
  with (OVERLAY/"dtbo").open("wb",buffering=0) as f:
   if f.write(blob)!=len(blob):raise RuntimeError("short overlay write")
  if (OVERLAY/"status").read_text().strip()!="applied":raise RuntimeError("DMA overlay not applied")
  dma=device("dma@40400000")
  if (dma/"of_node/reg").read_bytes()!=bytes.fromhex("4040000000010000"):raise RuntimeError("DMA address mismatch")
  if not (dma/"driver").exists() or (dma/"driver").resolve().name!="xilinx-vdma":raise RuntimeError("Xilinx DMA controller not bound")
  subprocess.run(["insmod",str(FW/"ax7020_dma_ring.ko")],check=True)
  for _ in range(25):
   try:c=client();break
   except RuntimeError:time.sleep(.1)
  else:raise RuntimeError("DMA client probe failed")
  if (c/"report").read_text().strip()!="READY":raise RuntimeError("DMA client not ready")
  if int((c/"guard_status").read_text(),0)&1:raise RuntimeError("guard unexpectedly armed")
  print("DMA_ATTACH_PASS",flush=True)
 except Exception:
  print("DMA_ATTACH_FAILED: leave state for diagnosis; do not reconfigure",flush=True)
  raise

def status():
 s={"overlay":(OVERLAY/"status").read_text().strip() if OVERLAY.exists() else "absent","module":MODULE.exists()}
 try:s["report"]=(client()/"report").read_text().strip()
 except RuntimeError:pass
 s["channels"]=[{"name":q.name,"device":str((q/"device").resolve())} for q in Path("/sys/class/dma").glob("dma*chan*")]
 print(json.dumps(s,indent=2))

def test(p,size):
 if p.base.active_profile()!="multi_ring_live" or not OVERLAY.exists():raise RuntimeError("MUT6 DMA not attached")
 if type(size)!=int or not 4096<=size<=1048576 or size%4:raise ValueError("DMA size")
 c=client()
 prior=(c/"report").read_text().strip()
 if prior.startswith("POISONED"):raise RuntimeError(prior)
 try:(c/"selftest").write_text(str(size)+"\n")
 except OSError:
  print((c/"report").read_text().strip(),flush=True);raise
 report=(c/"report").read_text().strip()
 if not report.startswith("PASS ") or ("bytes="+str(size)+" ") not in report or "errors=0" not in report:raise RuntimeError(report)
 vals=dict(x.split("=") for x in report.split()[1:])
 elapsed=int(vals["elapsed_ns"])
 print(json.dumps({"result":"DMA_LOOPBACK_PASS","bytes":size,"elapsed_ns":elapsed,"payload_MBps":round(size*1000/elapsed,3),"errors":0}),flush=True)

def detach(p):
 if p.base.active_profile()!="multi_ring_live" or not OVERLAY.exists():raise RuntimeError("DMA not attached")
 report=(client()/"report").read_text().strip()
 if not(report=="READY" or report.startswith("PASS ") or report.startswith("CAPTURE_PASS ") or report.startswith("RING_PASS ") or report.startswith("RING_STOPPED ") or report.startswith("RING_EXPIRED ") or (report.startswith("FAIL ") and "terminated" in report)):raise RuntimeError("unsafe DMA detach: "+report)
 subprocess.run(["rmmod","ax7020_dma_ring"],check=True)
 if MODULE.exists():raise RuntimeError("module still loaded")
 OVERLAY.rmdir()
 if any((REGION/n).exists() for n in ("dma@40400000","ax7020-dma-ring@41220000")):raise RuntimeError("DMA nodes still present")
 if any("40400000" in str((q/"device").resolve()) for q in Path("/sys/class/dma").glob("dma*chan*")):raise RuntimeError("DMA channels remain")
 print("DMA_DETACH_PASS",flush=True)

def capture(p,frames,interval,save=False,emit=True,done_callback=None,prepared=None):
 import struct,os
 if prepared is None and (p.base.active_profile()!="multi_ring_live" or not OVERLAY.exists()):raise RuntimeError("MUT6 DMA not attached")
 if type(frames)!=int or type(interval)!=int or not 1<=frames<=65535 or not 8<=interval<=32767 or frames*interval>50000000:raise ValueError("capture range")
 c=client() if prepared is None else prepared
 if prepared is None and (c/"report").read_text().startswith("POISONED"):raise RuntimeError("poisoned DMA")
 try:(c/"capture").write_text("%d %d\n"%(frames,interval))
 except OSError:
  print((c/"report").read_text().strip(),flush=True);raise
 overlap=done_callback() if done_callback is not None else None
 report=(c/"report").read_text().strip()
 if not report.startswith("CAPTURE_PASS "):raise RuntimeError(report)
 fields=dict(q.split("=") for q in report.split()[1:])
 if int(fields["frames"])!=frames or int(fields["interval"])!=interval or int(fields["bytes"])!=frames*16 or fields["errors"]!="0":raise RuntimeError("capture report mismatch")
 raw=(c/"capture_data").read_bytes()
 if len(raw)!=frames*16:raise RuntimeError("capture buffer size mismatch")
 records=list(struct.iter_unpack("<IIII",raw))
 if any((b[0]-a[0])&0xffffffff!=interval for a,b in zip(records,records[1:])) or any(r[3]>15 for r in records):raise RuntimeError("timestamp/frame corruption")
 masks=[r[1]|(r[2]<<32)|(r[3]<<64) for r in records]
 unique=sorted(set(masks))
 result={"result":"DMA_CAPTURE_PASS","frames":frames,"bytes":len(raw),"interval_cycles":interval,"sample_rate_hz":100000000/interval,"first_timestamp":records[0][0],"last_timestamp":records[-1][0],"distinct_masks":len(unique),"first_masks":[hex(x) for x in unique[:16]],"sha256":hashlib.sha256(raw).hexdigest(),"elapsed_ns":int(fields["elapsed_ns"])}
 if save:
  folder=ROOT/"captures";folder.mkdir(mode=0o700,exist_ok=True)
  out=folder/("capture-%d.bin"%time.time_ns())
  fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
  result["file"]=str(out)
 if overlap is not None:result["overlap"]=overlap
 if emit:print(json.dumps(result),flush=True)
 return result

def backend():
 import parallelctl
 p=parallelctl.backend()
 p.base.PROFILES["multi_ring"]=("firmware-multi-ring","multiprotocol_ring.bit.bin",0x4d555435)
 p.base.PROFILES["multi_ring_live"]=("firmware-multi-ring-live","multiprotocol_ring_live.bit.bin",0x4d555436)
 return p

def guard():
 c=client();v=int((c/"guard_status").read_text(),0)
 return {"allow":bool(v&1),"external_permit":bool(v&2),"stable":bool(v&4),"zero_seen":bool(v&8),"raw":hex(v)}

def ring_test(periods,interval):
 if not 1<=periods<=65536 or not 8<=interval<=1000 or periods*16384*interval>12000000000:
  raise ValueError("ring test range")
 c=client()
 try:(c/"ringtest").write_text(f"{periods} {interval}\n")
 except OSError:
  print((c/"report").read_text().strip(),flush=True);raise
 report=(c/"report").read_text().strip()
 if not report.startswith("RING_PASS ") or "errors=0" not in report or "terminated" not in report:
  raise RuntimeError(report)
 fields=dict(x.split("=") for x in report.split()[1:-1])
 if int(fields["periods"])!=periods or int(fields["bytes"])!=periods*262144:
  raise RuntimeError("ring report mismatch")
 out={"result":"RING_PASS","periods":periods,"wraps":int(fields["wraps"]),"bytes":int(fields["bytes"]),"elapsed_ns":int(fields["elapsed_ns"]),"callbacks":int(fields["callbacks"]),"sample_rate_hz":100000000/interval,"errors":0}
 print(json.dumps(out),flush=True)

def ring_stream(periods,interval,save=False):
 # Userspace path is deliberately rate-limited until measured on Cortex-A9.
 # The kernel-only ring-test supports the full candidate hardware rate.
 import struct,os
 if not 1<=periods<=100000 or not 500<=interval<=1000 or periods*16384*interval>360000000000:
  raise ValueError("stream test range: 500..1000 cycles, <=1 hour")
 c=client();digest=hashlib.sha256();out=None;path=None;started=False
 try:
  if save:
   folder=ROOT/"captures";folder.mkdir(mode=0o700,exist_ok=True)
   path=folder/("ring-%d.partial"%time.time_ns())
   fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);out=os.fdopen(fd,"wb")
  (c/"ring_start").write_text(str(interval)+"\n");started=True
  for seq in range(periods):
   (c/"ring_next").write_text("1\n")
   report=(c/"report").read_text().strip()
   if not report.startswith("RING_PERIOD ") or "errors=0" not in report:raise RuntimeError(report)
   fields=dict(x.split("=") for x in report.split()[1:])
   if int(fields["seq"])!=seq or int(fields["frames"])!=16384:raise RuntimeError("ring sequence")
   data=(c/"capture_data").read_bytes()
   if len(data)!=262144:raise RuntimeError("period size")
   for i,(stamp,lo,mid,hi) in enumerate(struct.iter_unpack("<IIII",data)):
    if stamp!=(((seq*16384+i+1)*interval-1)&0xffffffff) or hi>15:raise RuntimeError("ring frame mismatch")
   digest.update(data)
   if out:out.write(data)
  (c/"ring_stop").write_text("1\n");started=False
  if out:
   out.flush();os.fsync(out.fileno());out.close();out=None
   final=path.with_suffix(".bin");path.rename(final);path=final
  print(json.dumps({"result":"RING_STREAM_PASS","periods":periods,"wraps":periods//16,"frames":periods*16384,"bytes":periods*262144,"sample_rate_hz":100000000/interval,"sha256":digest.hexdigest(),"file":str(path) if path else None}),flush=True)
 finally:
  if started:
   (c/"ring_stop").write_text("1\n")
  if out:out.close()
  # Incomplete files keep the .partial suffix; never represent them as valid.

def main():
 import argparse
 a=argparse.ArgumentParser(description="MUT6 candidate; physical output arming not exposed")
 a.add_argument("command",choices=["verify","load","switch","status","attach","detach","test","capture","ring-test","ring-stream","guard-status","guard-disarm","ring-stop"])
 a.add_argument("--confirm-isolated",action="store_true")
 a.add_argument("--size",type=int,default=1048576)
 a.add_argument("--frames",type=int,default=4096)
 a.add_argument("--periods",type=int,default=64)
 a.add_argument("--interval",type=int,default=1000)
 a.add_argument("--save",action="store_true")
 args=a.parse_args();p=backend()
 with p.base.lock():
  if args.command=="verify":
   p.base.verify("multi_ring_live");verify();print("RING_PACKAGE_HASH_PASS");return
  if args.command in ("load","switch"):
   p.base.program("multi_ring_live",args.confirm_isolated,args.command=="switch");return
  if p.base.active_profile()!="multi_ring_live":raise RuntimeError("MUT6 is not active")
  if args.command=="status":status();return
  if args.command=="attach":attach(p);return
  if args.command=="detach":detach(p);return
  if args.command=="test":test(p,args.size);return
  if args.command=="capture":capture(p,args.frames,args.interval,args.save);return
  if args.command=="ring-test":ring_test(args.periods,args.interval);return
  if args.command=="ring-stream":ring_stream(args.periods,args.interval,args.save);return
  if args.command=="guard-status":print(json.dumps(guard()));return
  if args.command=="guard-disarm":(client()/"guard_disarm").write_text("1\n");print(json.dumps(guard()));return
  if args.command=="ring-stop":(client()/"ring_stop").write_text("1\n");print((client()/"report").read_text().strip());return

if __name__=="__main__":
 import sys
 try:main()
 except Exception as e:print("FAIL: "+str(e),file=sys.stderr);sys.exit(1)
