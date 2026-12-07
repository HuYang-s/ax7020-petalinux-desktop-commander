#!/usr/bin/env python3
"""AX7020 fixed-register profile loader. All PL switching requires physical isolation."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import mmap
import os
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
MANAGER = Path("/sys/class/fpga_manager/fpga0")
REGIONS = Path("/sys/kernel/config/device-tree/overlays")
OVERLAY = REGIONS / "ax7020-axi-control"
FW_PATH = Path("/sys/module/firmware_class/parameters/path")
REGION = Path("/sys/firmware/devicetree/base/fpga-full")
UIO = Path("/sys/class/uio")
DRIVER = Path("/sys/bus/platform/drivers/uio_pdrv_genirq")
PLATFORM = Path("/sys/bus/platform/devices")
DEVICES = {"ax7020-pl-command": (0x41200000, "pl-command@41200000"),
           "ax7020-pl-status": (0x41210000, "pl-status@41210000")}
PROFILES = {"v1": ("firmware", "axi_control.bit.bin", 0x41584931),
            "v2": ("firmware-v2", "axi_control_v2.bit.bin", 0x41584932)}
XOR = 0xA5C35A3C
TRIGGER = 0x504C5332

def read(p):
    return p.read_text().strip()

def write(p, s):
    p.write_text(s + "\n")

@contextlib.contextmanager
def lock():
    with (ROOT / ".pl.lock").open("a") as fp:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        yield

def verify(profile):
    directory, name, _ = PROFILES[profile]
    fw = ROOT / directory
    m = json.loads((fw / "manifest.json").read_text())
    if set(m["sha256"]) != {name, "axi_control.dts"}:
        raise RuntimeError("unexpected firmware manifest")
    for n, h in m["sha256"].items():
        if hashlib.sha256((fw / n).read_bytes()).hexdigest() != h:
            raise RuntimeError("firmware hash mismatch: " + n)
    return fw, name

def overlay_blob():
    p = ROOT / "firmware-v2/axi_control.dts"
    verify("v2")  # also authenticates common UIO-only DTS by its local hash manifest
    out = ROOT / "firmware-v2/uio-only.dtbo"
    from dt_context import compile_overlay
    # Compile after the old node-only overlay is removed (see program).
    return compile_overlay(p, REGION, out)

def find_uio(name):
    address, node = DEVICES[name]
    matches = [p for p in UIO.glob("uio*")
               if (p/"name").exists() and read(p/"name") == name]
    if len(matches) != 1:
        raise RuntimeError("missing/ambiguous UIO " + name)
    u = matches[0]
    m = u/"maps/map0"
    vals = tuple(int(read(m/k),0) for k in ("addr","size","offset"))
    if vals != (address,0x10000,0):
        raise RuntimeError("unexpected map " + name)
    if (u/"device/of_node").resolve() != (REGION/node).resolve():
        raise RuntimeError("unexpected UIO OF node " + name)
    return Path("/dev") / u.name

def check_operating():
    if read(MANAGER/"state") != "operating":
        raise RuntimeError("FPGA not operating")
    if not OVERLAY.is_dir() or read(OVERLAY/"status") != "applied":
        raise RuntimeError("expected overlay not applied")
    for name in DEVICES:
        find_uio(name)

def bind_expected():
    for name, (address,node) in DEVICES.items():
        try:
            find_uio(name)
            continue
        except RuntimeError:
            pass
        expected = REGION/node
        devices = [p for p in PLATFORM.iterdir()
                   if (p/"of_node").exists() and (p/"of_node").resolve()==expected.resolve()]
        if len(devices)!=1:
            raise RuntimeError("missing/ambiguous platform node " + node)
        dev=devices[0]
        if (dev/"driver").exists():
            raise RuntimeError("already bound to another driver")
        if (dev/"of_node/reg").read_bytes()!=struct.pack(">II",address,0x10000):
            raise RuntimeError("DT address mismatch")
        write(dev/"driver_override","uio_pdrv_genirq")
        write(DRIVER/"bind",dev.name)
        find_uio(name)

@contextlib.contextmanager
def mapped(name, writable=False):
    dev=find_uio(name)
    fd=os.open(dev, os.O_RDWR if writable else os.O_RDONLY)
    try:
        with mmap.mmap(fd,4096,flags=mmap.MAP_SHARED,
                       prot=mmap.PROT_READ | (mmap.PROT_WRITE if writable else 0)) as mm:
            yield mm
    finally:
        os.close(fd)

def rd(mm,offset):
    return struct.unpack_from("<I",mm,offset)[0]

def wr(mm,offset,v):
    struct.pack_into("<I",mm,offset,v)

def active_profile():
    check_operating()
    with mapped("ax7020-pl-status") as st:
        ident=rd(st,0)
    for p, (_,_,expected) in PROFILES.items():
        if ident==expected:
            return p
    raise RuntimeError("unknown firmware ID: %08x"%ident)

def ensure_no_users():
    paths={str(find_uio(n)) for n in DEVICES}
    own=os.getpid()
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal() or int(proc.name)==own:
            continue
        try:
            for f in (proc/"fd").iterdir():
                try:
                    if os.readlink(f) in paths:
                        raise RuntimeError("UIO held by PID "+proc.name)
                except FileNotFoundError:
                    continue
            for line in (proc/"maps").read_text().splitlines():
                if line.split()[-1:] and line.split()[-1] in paths:
                    raise RuntimeError("UIO mapped by PID "+proc.name)
        except (FileNotFoundError, ProcessLookupError):
            continue

def program(profile, isolated, replace):
    if not isolated:
        raise RuntimeError("Disconnect external PL wiring and actuator power first.")
    fw,name=verify(profile)
    if not REGIONS.is_dir() or not DRIVER.is_dir():
        raise RuntimeError("kernel prerequisites missing")
    if read(MANAGER/"flags")!="0":
        raise RuntimeError("unexpected manager flags")
    for key in ("#address-cells", "#size-cells"):
        if (REGION/key).read_bytes() != struct.pack(">I",1):
            raise RuntimeError("unexpected FPGA region address/size cells")
    others=[p for p in REGIONS.iterdir() if p!=OVERLAY]
    if others:
        raise RuntimeError("unrelated overlays exist")
    if OVERLAY.exists():
        if not replace:
            raise RuntimeError("existing overlay: use switch")
        old=active_profile()
        print("PREVIOUS_PROFILE="+old,flush=True)
        expected={find_uio(n).name for n in DEVICES}
        if {p.name for p in UIO.glob("uio*")} != expected:
            raise RuntimeError("unrelated UIO devices exist")
        ensure_no_users()
        with mapped("ax7020-pl-command",True) as c:
            wr(c,0,0)
        ensure_no_users()
        OVERLAY.rmdir()
    elif replace:
        raise RuntimeError("no existing overlay; use load")
    if any(UIO.glob("uio*")) or any((REGION/n).exists() for _,n in DEVICES.values()):
        raise RuntimeError("residual UIO/DT nodes: do not reconfigure")
    if (REGION/"firmware-name").exists():
        raise RuntimeError("residual firmware-name property")
    blob=overlay_blob()
    original=FW_PATH.read_bytes()
    if not original.endswith(b"\n"):
        raise RuntimeError("unexpected firmware path format")
    try:
        FW_PATH.write_bytes(str(fw).encode())
        if FW_PATH.read_bytes()!=str(fw).encode()+b"\n":
            raise RuntimeError("firmware search path mismatch")
        (MANAGER/"firmware").write_bytes(name.encode())
        if read(MANAGER/"state")!="operating":
            raise RuntimeError("manager not operating after programming")
    finally:
        FW_PATH.write_bytes(original[:-1] or b"\x00")
    OVERLAY.mkdir()
    with (OVERLAY/"dtbo").open("wb",buffering=0) as f:
        if f.write(blob)!=len(blob):
            raise RuntimeError("short overlay write")
    if read(OVERLAY/"status")!="applied":
        raise RuntimeError("overlay not applied")
    bind_expected()
    if active_profile()!=profile:
        raise RuntimeError("hardware identity mismatch after switch")
    print("PL_PROFILE_LOAD_PASS="+profile,flush=True)

def selftest():
    profile=active_profile()
    with mapped("ax7020-pl-status") as st, mapped("ax7020-pl-command",True) as cmd:
        c0=rd(st,8);time.sleep(.02);c1=rd(st,8)
        if c1==c0:
            raise RuntimeError("PL counter stopped")
        patterns=[0,0xffffffff,0x12345678,0xaaaaaaaa,0x55555555]
        patterns += [1<<i for i in range(32)]
        try:
            for v in patterns:
                wr(cmd,0,v)
                if rd(cmd,8)!=(v^XOR):
                    raise RuntimeError("loopback mismatch %08x"%v)
        finally:
            wr(cmd,0,0)
    print(json.dumps({"result":"AXI_LOOPBACK_PASS","profile":profile,
                      "id":hex(PROFILES[profile][2]),"counter_delta":(c1-c0)&0xffffffff,
                      "patterns_passed":len(patterns)}))

def pulse(isolated):
    if not isolated:
        raise RuntimeError("Only bench test with external actuator disconnected.")
    if active_profile()!="v2":
        raise RuntimeError("pulse requires v2 firmware")
    with mapped("ax7020-pl-command",True) as cmd:
        try:
            wr(cmd,0,0); time.sleep(.02)
            wr(cmd,0,TRIGGER); start=time.monotonic()
            if rd(cmd,8)!=1:
                raise RuntimeError("pulse did not start")
            print("PL_INTERNAL_OUTPUT_HIGH",flush=True)
            while time.monotonic()-start < 4.0:
                if rd(cmd,8)==0:
                    elapsed=time.monotonic()-start
                    if not (2.8 <= elapsed <=3.3):
                        raise RuntimeError("unexpected pulse duration %.3f"%elapsed)
                    print(json.dumps({"result":"PL_AUTO_OFF_PASS","elapsed_s":round(elapsed,3)}),flush=True)
                    time.sleep(.05)
                    if rd(cmd,8)!=0:
                        raise RuntimeError("stale trigger reactivated output")
                    return
                time.sleep(.01)
            raise RuntimeError("hardware pulse failed to turn off")
        finally:
            wr(cmd,0,0)

def status():
    s={"manager":read(MANAGER/"state"),
       "overlay":read(OVERLAY/"status") if OVERLAY.exists() else "absent",
       "uio":[p.name for p in UIO.glob("uio*")]}
    # Status is deliberately non-MMIO; selftest reads hardware ID.
    print(json.dumps(s))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["status","verify","load","switch","selftest","pulse","stop"])
    p.add_argument("--profile",choices=tuple(PROFILES),default="v2")
    p.add_argument("--confirm-isolated",action="store_true")
    a=p.parse_args()
    with lock():
        if a.command=="status":status()
        elif a.command=="verify":verify(a.profile);print("FIRMWARE_HASH_PASS="+a.profile)
        elif a.command in ("load","switch"):program(a.profile,a.confirm_isolated,a.command=="switch")
        elif a.command=="selftest":selftest()
        elif a.command=="pulse":pulse(a.confirm_isolated)
        else:
            active_profile()
            with mapped("ax7020-pl-command",True) as c:wr(c,0,0)
            print("COMMAND_CLEARED")

if __name__=="__main__":
    try:main()
    except Exception as e:
        print("FAIL: "+str(e),file=sys.stderr);sys.exit(1)
