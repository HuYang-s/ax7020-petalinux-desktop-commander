#!/usr/bin/env python3
"""Package the already-generated Zynq-7000 bitstream for the FPGA manager."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parent
fw = root / "firmware"
if len(sys.argv) != 2:
    raise SystemExit("usage: python package.py <absolute path to bootgen executable>")
bootgen = Path(sys.argv[1]).resolve()
subprocess.run([str(bootgen), "-image", "bitstream.bif", "-arch", "zynq",
                "-process_bitstream", "bin", "-w", "on"], cwd=root, check=True)
shutil.copy2(root / "axi_control.bit.bin", fw / "axi_control.bit.bin")
names = ("axi_control.bit.bin", "axi_control.dts")
manifest = {"board":"AX7020", "design":"axi-control-v1",
            "sha256":{n:hashlib.sha256((fw/n).read_bytes()).hexdigest() for n in names}}
(fw / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(json.dumps(manifest, indent=2))
