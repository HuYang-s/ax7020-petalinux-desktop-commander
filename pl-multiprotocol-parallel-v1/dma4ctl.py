#!/usr/bin/env python3
"""AX7020 dedicated DMA overlay/client, bounded kernel-owned buffers."""
from pathlib import Path
import hashlib,json,subprocess,time
ROOT=Path(__file__).resolve().parent
FW=ROOT/"firmware-multi-capture"
OVERLAYS=Path("/sys/kernel/config/device-tree/overlays")
OVERLAY=OVERLAYS/"ax7020-dma-capture"
REGION=Path("/sys/firmware/devicetree/base/fpga-full")
PLATFORM=Path("/sys/bus/platform/devices")
MODULE=Path("/sys/module/ax7020_dma_capture")

def verify():
 m=json.loads((FW/"dma-manifest.json").read_text())
 if set(m["sha256"])!={"dma.dts","ax7020_dma_capture.ko"}:raise RuntimeError("DMA manifest schema")
 for n,h in m["sha256"].items():
  if hashlib.sha256((FW/n).read_bytes()).hexdigest()!=h:raise RuntimeError("DMA hash mismatch "+n)

def device(node):
 expected=REGION/node
 candidates=[p for p in PLATFORM.iterdir() if (p/"of_node").exists() and (p/"of_node").resolve()==expected.resolve()]
 if len(candidates)!=1:raise RuntimeError("missing/ambiguous DMA device "+node)
 return candidates[0]

def client():
 p=device("ax7020-dma-capture@41220000")
 if not (p/"driver").exists() or (p/"driver").resolve().name!="ax7020_dma_capture":raise RuntimeError("DMA client not bound")
 if (p/"of_node/reg").read_bytes()!=bytes.fromhex("4122000000010000"):raise RuntimeError("capture control address mismatch")
 if not (p/"report").exists():raise RuntimeError("DMA report absent")
 return p

def attach(p):
 if p.base.active_profile()!="multi_capture":raise RuntimeError("load MUT4 first")
 p.base.verify("multi_capture");verify()
 if set(OVERLAYS.iterdir())!={p.base.OVERLAY} or MODULE.exists():raise RuntimeError("unexpected overlay/module; inspect")
 if any((REGION/n).exists() for n in ("dma@40400000","ax7020-dma-capture@41220000")):raise RuntimeError("residual DMA nodes")
 for k in ("#address-cells","#size-cells"):
  if (REGION/k).read_bytes()!=b"\0\0\0\1":raise RuntimeError("region cells")
 out=FW/"dma.dtbo"
 subprocess.run(["dtc","-I","dts","-O","dtb","-o",str(out),str(FW/"dma.dts")],check=True)
 blob=out.read_bytes()
 OVERLAY.mkdir()
 try:
  with (OVERLAY/"dtbo").open("wb",buffering=0) as f:
   if f.write(blob)!=len(blob):raise RuntimeError("short overlay write")
  if (OVERLAY/"status").read_text().strip()!="applied":raise RuntimeError("DMA overlay not applied")
  dma=device("dma@40400000")
  if (dma/"of_node/reg").read_bytes()!=bytes.fromhex("4040000000010000"):raise RuntimeError("DMA address mismatch")
  if not (dma/"driver").exists() or (dma/"driver").resolve().name!="xilinx-vdma":raise RuntimeError("Xilinx DMA controller not bound")
  subprocess.run(["insmod",str(FW/"ax7020_dma_capture.ko")],check=True)
  for _ in range(25):
   try:c=client();break
   except RuntimeError:time.sleep(.1)
  else:raise RuntimeError("DMA client probe failed")
  if (c/"report").read_text().strip()!="READY":raise RuntimeError("DMA client not ready")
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
 if p.base.active_profile()!="multi_capture" or not OVERLAY.exists():raise RuntimeError("MUT4 DMA not attached")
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
 if p.base.active_profile()!="multi_capture" or not OVERLAY.exists():raise RuntimeError("DMA not attached")
 report=(client()/"report").read_text().strip()
 if not(report=="READY" or report.startswith("PASS ") or report.startswith("CAPTURE_PASS ") or (report.startswith("FAIL ") and "terminated" in report)):raise RuntimeError("unsafe DMA detach: "+report)
 subprocess.run(["rmmod","ax7020_dma_capture"],check=True)
 if MODULE.exists():raise RuntimeError("module still loaded")
 OVERLAY.rmdir()
 if any((REGION/n).exists() for n in ("dma@40400000","ax7020-dma-capture@41220000")):raise RuntimeError("DMA nodes still present")
 if any("40400000" in str((q/"device").resolve()) for q in Path("/sys/class/dma").glob("dma*chan*")):raise RuntimeError("DMA channels remain")
 print("DMA_DETACH_PASS",flush=True)

def capture(p,frames,interval,save=False,emit=True,done_callback=None,prepared=None):
 import struct,os
 if prepared is None and (p.base.active_profile()!="multi_capture" or not OVERLAY.exists()):raise RuntimeError("MUT4 DMA not attached")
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
