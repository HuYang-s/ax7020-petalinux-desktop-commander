"""Compile a node-only overlay with explicit live parent cell context.
The temporary cell properties are removed before applying: changing an existing
base node property is forbidden, even when the value would be identical.
"""
import subprocess,tempfile,struct,re
from pathlib import Path

def compile_overlay(source,region,output):
 source=Path(source);region=Path(region);output=Path(output)
 for key in ("#address-cells","#size-cells"):
  if (region/key).read_bytes()!=struct.pack(">I",1):raise RuntimeError("unexpected live parent "+key)
 text=source.read_text()
 if text.count('target-path = "/fpga-full";')!=1 or text.count("__overlay__ {")!=1:raise RuntimeError("unexpected overlay shape")
 text=text.replace("__overlay__ {","__overlay__ {\n #address-cells = <1>;\n #size-cells = <1>;",1)
 def run(*args):
  r=subprocess.run(args,check=True,capture_output=True,text=True)
  if r.stderr.strip():raise RuntimeError("device tree diagnostics: "+r.stderr)
  return r.stdout
 with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
  p=Path(tmp)/"context.dts";b=Path(tmp)/"compiled.dtbo";p.write_text(text)
  run("dtc","-I","dts","-O","dtb","-o",str(b),str(p))
  parent="/fragment@0/__overlay__"
  # Only new child nodes, never update properties of /fpga-full.
  for key in ("#address-cells","#size-cells"):run("fdtput","-d",str(b),parent,key)
  if run("fdtget","-p",str(b),parent).strip():raise RuntimeError("overlay parent properties prohibited")
  if "__symbols__" in run("fdtget","-l",str(b),"/").split():raise RuntimeError("overlay exported symbols prohibited")
  for node in run("fdtget","-l",str(b),parent).split():
   if (region/node).exists():raise RuntimeError("overlay would modify existing node "+node)
  blob=b.read_bytes()
  output.write_bytes(blob)
 print("DT_CONTEXT_CHECK_PASS_NO_WARNINGS",source.name,flush=True)
 return blob
