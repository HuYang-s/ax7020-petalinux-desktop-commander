#!/usr/bin/env python3
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent;fw=root/"firmware"
if len(sys.argv)!=2:raise SystemExit("usage: python package.py <bootgen executable>")
log=(root/"build-safe.log").read_text(errors="replace")
if not any(x.strip()=="PER2_IOBUF_COUNT=68" for x in log.splitlines()) or not any(x.strip()=="AXI_CONTROL_BUILD_PASS" for x in log.splitlines()):
 raise SystemExit("no verified safe implementation; refusing to package")
subprocess.run([str(Path(sys.argv[1]).resolve()),"-image","bitstream.bif","-arch","zynq","-process_bitstream","bin","-w","on"],cwd=root,check=True)
shutil.copy2(root/"axi_control.bit.bin",fw/"multiprotocol_parallel.bit.bin")
m={"board":"AX7020","design":"multi_parallel","sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in ("multiprotocol_parallel.bit.bin","axi_control.dts")}}
(fw/"manifest.json").write_text(json.dumps(m,indent=2)+"\n");print(json.dumps(m,indent=2))

extra={"sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in ("dma.dts","ax7020_dma_loopback.ko")}}
(fw/"dma-manifest.json").write_text(json.dumps(extra,indent=2)+"\n")
print(json.dumps(extra,indent=2))
