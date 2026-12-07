#!/usr/bin/env python3
import hashlib,json,shutil,subprocess,sys,zipfile,xml.etree.ElementTree as E
from pathlib import Path
root=Path(__file__).resolve().parent;fw=root/"firmware"
if len(sys.argv)!=2:raise SystemExit("usage: python package.py <bootgen executable>")
log=(root/"build-live.log").read_text(errors="replace")
if not any(x.strip()=="MUT5_IOBUF_COUNT=67" for x in log.splitlines()) or not any(x.strip()=="AXI_CONTROL_BUILD_PASS" for x in log.splitlines()):
 raise SystemExit("no verified safe implementation; refusing to package")
assert (root/"axi_control.bit").stat().st_mtime >= (root/"build_live"/"axi_control.xpr").stat().st_mtime, "stale bitstream"
with zipfile.ZipFile(root/"axi_control.xsa") as z:
 r=E.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".hwh"))))
 d=next(m for m in r.iter("MODULE") if m.get("INSTANCE")=="dma")
 a={q.get("NAME"):q.get("VALUE") for q in d.findall("./PARAMETERS/PARAMETER")}
 assert a["C_INCLUDE_SG"]=="1" and a["C_SG_INCLUDE_STSCNTRL_STRM"]=="0"
subprocess.run([str(Path(sys.argv[1]).resolve()),"-image","bitstream.bif","-arch","zynq","-process_bitstream","bin","-w","on"],cwd=root,check=True)
shutil.copy2(root/"axi_control.bit.bin",fw/"multiprotocol_ring_live.bit.bin")
m={"board":"AX7020","design":"multi_ring_live","sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in ("multiprotocol_ring_live.bit.bin","axi_control.dts")}}
(fw/"manifest.json").write_text(json.dumps(m,indent=2)+"\n");print(json.dumps(m,indent=2))

extra={"sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in ("dma.dts","ax7020_dma_ring.ko")}}
(fw/"dma-manifest.json").write_text(json.dumps(extra,indent=2)+"\n")
print(json.dumps(extra,indent=2))
