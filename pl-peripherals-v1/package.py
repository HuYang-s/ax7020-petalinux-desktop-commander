#!/usr/bin/env python3
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parent
fw=root/"firmware"
if len(sys.argv)!=2:raise SystemExit("usage: python package.py <bootgen executable>")
subprocess.run([str(Path(sys.argv[1]).resolve()),"-image","bitstream.bif","-arch","zynq","-process_bitstream","bin","-w","on"],cwd=root,check=True)
shutil.copy2(root/"axi_control.bit.bin",fw/"peripheral.bit.bin")
m={"board":"AX7020","design":"periph-v1","sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in ("peripheral.bit.bin","axi_control.dts")}}
(fw/"manifest.json").write_text(json.dumps(m,indent=2)+"\n")
print(json.dumps(m,indent=2))
