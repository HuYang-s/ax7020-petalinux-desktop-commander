#!/usr/bin/env python3
"""Build the v2 firmware package from the Vivado-produced bitstream."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root=Path(__file__).resolve().parent
fw=root/"firmware"
if len(sys.argv)!=2:
    raise SystemExit("usage: python package.py <absolute path to bootgen executable>")
bootgen=Path(sys.argv[1]).resolve()
subprocess.run([str(bootgen),"-image","bitstream.bif","-arch","zynq",
                "-process_bitstream","bin","-w","on"],cwd=root,check=True)
shutil.copy2(root/"axi_control.bit.bin",fw/"axi_control_v2.bit.bin")
m={"board":"AX7020","design":"axi-control-v2",
   "sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest()
             for n in ("axi_control_v2.bit.bin","axi_control.dts")}}
(fw/"manifest.json").write_text(json.dumps(m,indent=2)+"\n")
print(json.dumps(m,indent=2))
