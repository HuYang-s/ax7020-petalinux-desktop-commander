#!/usr/bin/env python3
"""Fixed-register AX7020 diagnostic controller; never access arbitrary physical addresses."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import mmap
import os
from pathlib import Path
import struct
import sys
import time

ROOT = Path(__file__).resolve().parent
FW = ROOT / "firmware"
MANAGER = Path("/sys/class/fpga_manager/fpga0")
REGIONS = Path("/sys/kernel/config/device-tree/overlays")
OVERLAY = REGIONS / "ax7020-axi-control"
FW_PATH = Path("/sys/module/firmware_class/parameters/path")
UIO = Path("/sys/class/uio")
DRIVER = Path("/sys/bus/platform/drivers/uio_pdrv_genirq")
PLATFORM = Path("/sys/bus/platform/devices")
DEVICES = {"ax7020-pl-command": (0x41200000, "pl-command@41200000"),
           "ax7020-pl-status": (0x41210000, "pl-status@41210000")}
ID = 0x41584931
XOR = 0xA5C35A3C

def read(p):
    return p.read_text().strip()

def write(p, s):
    p.write_text(s + "\n")

def verify():
    manifest = json.loads((FW / "manifest.json").read_text())
    if set(manifest["sha256"]) != {"axi_control.bit.bin", "axi_control.dts"}:
        raise RuntimeError("unexpected firmware manifest")
    for name, expected in manifest["sha256"].items():
        actual = hashlib.sha256((FW / name).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError("hash mismatch: " + name)
    return manifest

@contextlib.contextmanager
def lock():
    with (ROOT / ".pl.lock").open("a") as fp:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        yield

def find_uio(name):
    address, _ = DEVICES[name]
    candidates = [p for p in UIO.glob("uio*")
                  if (p / "name").exists() and read(p / "name") == name]
    if len(candidates) != 1:
        raise RuntimeError("missing or ambiguous UIO: " + name)
    node = candidates[0]
    m = node / "maps/map0"
    if (int(read(m/"addr"), 0), int(read(m/"size"), 0),
        int(read(m/"offset"), 0)) != (address, 0x10000, 0):
        raise RuntimeError("unexpected UIO map: " + name)
    return Path("/dev") / node.name

def check_operating():
    if read(MANAGER / "state") != "operating":
        raise RuntimeError("FPGA manager is not operating")
    if not OVERLAY.is_dir() or read(OVERLAY / "status") != "applied":
        raise RuntimeError("expected overlay is not applied")

def bind_expected():
    # Use existing UIO driver only for the exact two newly created DT nodes.
    for name, (address, node) in DEVICES.items():
        try:
            find_uio(name)
            continue
        except RuntimeError:
            pass
        expected_node = Path("/sys/firmware/devicetree/base/fpga-full") / node
        candidates = [p for p in PLATFORM.iterdir()
                      if (p/"of_node").exists() and
                      (p/"of_node").resolve() == expected_node.resolve()]
        if len(candidates) != 1:
            raise RuntimeError("platform node missing/ambiguous: " + node)
        dev = candidates[0]
        if (dev/"driver").exists():
            raise RuntimeError("node already owned by another driver: " + node)
        reg = (dev/"of_node/reg").read_bytes()
        if reg != struct.pack(">II", address, 0x10000):
            raise RuntimeError("unexpected DT reg")
        write(dev/"driver_override", "uio_pdrv_genirq")
        write(DRIVER/"bind", dev.name)
        find_uio(name)

def load(isolated):
    if not isolated:
        raise RuntimeError("Physically disconnect external actuator power and PL wiring before load.")
    verify()
    if not REGIONS.is_dir() or not DRIVER.is_dir():
        raise RuntimeError("configfs overlay or UIO driver missing")
    if any(REGIONS.iterdir()) or any(UIO.glob("uio*")):
        raise RuntimeError("other/previous overlays or UIO devices exist; inspect before replacing")
    if read(MANAGER/"flags") != "0":
        raise RuntimeError("unexpected FPGA manager flags")
    import subprocess
    subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o",
                    str(FW/"axi_control.dtbo"), str(FW/"axi_control.dts")], check=True)
    blob = (FW/"axi_control.dtbo").read_bytes()
    old_path = read(FW_PATH)
    try:
        FW_PATH.write_bytes(str(FW).encode())
        if FW_PATH.read_bytes() != str(FW).encode() + b"\n":
            raise RuntimeError("firmware search path readback mismatch")
        OVERLAY.mkdir()
        # configfs binary attributes must receive the complete overlay.
        with (OVERLAY/"dtbo").open("wb", buffering=0) as fd:
            if fd.write(blob) != len(blob):
                raise RuntimeError("short overlay write")
        check_operating()
        bind_expected()
    except Exception:
        # Leave evidence and stop; no MMIO or second automatic programming attempt.
        print("LOAD FAILED: inspect manager state and overlay before retry", file=sys.stderr)
        raise
    finally:
        FW_PATH.write_bytes(old_path.encode() if old_path else b"\x00")
    print("PL_LOAD_PASS")

@contextlib.contextmanager
def mapped(name, writable=False):
    dev = find_uio(name)
    fd = os.open(dev, os.O_RDWR if writable else os.O_RDONLY)
    try:
        with mmap.mmap(fd, 4096, flags=mmap.MAP_SHARED,
                       prot=mmap.PROT_READ | (mmap.PROT_WRITE if writable else 0)) as mm:
            yield mm
    finally:
        os.close(fd)

def rd(mm, offset):
    return struct.unpack_from("<I", mm, offset)[0]

def wr(mm, offset, val):
    struct.pack_into("<I", mm, offset, val)

def selftest():
    check_operating()
    with mapped("ax7020-pl-status") as st, mapped("ax7020-pl-command", True) as cmd:
        if rd(st, 0) != ID:
            raise RuntimeError("firmware identity mismatch")
        c0 = rd(st, 8)
        time.sleep(0.02)
        c1 = rd(st, 8)
        if c1 == c0:
            raise RuntimeError("PL counter is not advancing")
        patterns = [0, 0xffffffff, 0x12345678, 0xaaaaaaaa, 0x55555555]
        patterns += [1 << i for i in range(32)]
        try:
            for v in patterns:
                wr(cmd, 0, v)
                got = rd(cmd, 8)
                if got != v ^ XOR:
                    raise RuntimeError("loopback mismatch: %08x -> %08x" % (v, got))
        finally:
            wr(cmd, 0, 0)
        print(json.dumps({"result":"AXI_LOOPBACK_PASS", "id":hex(ID),
                          "counter_before":c0, "counter_after":c1,
                          "patterns_passed":len(patterns)}))

def status():
    result = {"manager":read(MANAGER/"state"),
              "overlay":read(OVERLAY/"status") if OVERLAY.is_dir() else "absent",
              "uio":[p.name for p in UIO.glob("uio*")]}
    print(json.dumps(result))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["status","verify","load","selftest"])
    p.add_argument("--confirm-isolated", action="store_true")
    args = p.parse_args()
    with lock():
        if args.command == "status": status()
        elif args.command == "verify": verify(); print("FIRMWARE_HASH_PASS")
        elif args.command == "load": load(args.confirm_isolated)
        else: selftest()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)
