#!/usr/bin/env python3
"""Versioned bench peripheral API. All output commands are bounded and require isolation."""
import argparse
import contextlib
import ctypes
import importlib.util
import json
import random
import time
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("plctl_v2",ROOT/"plctl-v2.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
base.PROFILES["periph"]=("firmware-periph","peripheral.bit.bin",0x50455231)
MODES={"off":0,"digital":1,"pwm":2}
OUT_PINS=["W19","R14","Y17","W15","Y14","P18","U15","P16"]
IN_PINS=["W18","P14","Y16","V15","W14","N17","U14","P15"]
SCHEMA=1

class Rejected(RuntimeError):
    def __init__(self, code,op):
        self.code=code
        super().__init__("PL rejected op %d status %d"%(op,code))

class Link:
    def __init__(self, mm):
        self.mm=mm
        self.seq=(self.read_word(8)>>31)&1
    def read_word(self,offset):
        return ctypes.c_uint32.from_buffer(self.mm,offset).value
    def write_word(self,offset,value):
        ctypes.c_uint32.from_buffer(self.mm,offset).value=value
    def request(self,op,ch=0,value=0):
        if not (1<=op<=15 and 0<=ch<8 and 0<=value<1<<24):
            raise ValueError("invalid request")
        self.seq^=1
        self.write_word(0,(self.seq<<31)|(op<<27)|(ch<<24)|value)
        end=time.monotonic()+.2
        while time.monotonic()<end:
            r=self.read_word(8)
            if r>>31==self.seq and ((r>>24)&15)==op:
                code=(r>>28)&7
                if code: raise Rejected(code,op)
                return r&0xffffff
        raise RuntimeError("PL acknowledgement timeout")
    def state(self):
        r=self.request(7)
        return {"input_mask":(r>>16)&255,"output_mask":(r>>8)&255,"running_mask":r&255}
    def config(self,ch):
        return dict(zip(("mode","period_us","high_us","duration_ms"),
                        (self.request(8,ch,k) for k in range(4))))
    def clear(self):
        self.write_word(0,0)
        end=time.monotonic()+.2
        while time.monotonic()<end:
            if self.read_word(8)==0:
                self.seq=0
                return
        raise RuntimeError("global clear acknowledgement timeout")

@contextlib.contextmanager
def link():
    if base.active_profile()!="periph":
        raise RuntimeError("load the periph profile first")
    with base.mapped("ax7020-pl-command",True) as mm:
        yield Link(mm)

def isolated(flag):
    if not flag:
        raise RuntimeError("Disconnect all external loads and confirm bench isolation.")

def validate_plan(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","channels"} or type(doc["schema"])!=int or doc["schema"]!=SCHEMA:
        raise ValueError("expected schema=1 and channels")
    entries=doc["channels"]
    if not isinstance(entries,list) or not 1<=len(entries)<=8:
        raise ValueError("expected 1 to 8 channels")
    seen=set(); out=[]
    for e in entries:
        if not isinstance(e,dict) or not {"channel","mode","duration_ms"}<=set(e) or set(e)-{"channel","mode","duration_ms","period_us","high_us"}:
            raise ValueError("invalid channel schema")
        ch=e["channel"];mode=e["mode"];ms=e["duration_ms"]
        if type(ch)!=int or not 0<=ch<8 or ch in seen or mode not in ("digital","pwm") or type(ms)!=int or not 1<=ms<=3000:
            raise ValueError("invalid channel, mode or duration")
        seen.add(ch)
        period=e.get("period_us",1000);high=e.get("high_us",0)
        if type(period)!=int or type(high)!=int or not 20<=period<=20000 or not 0<=high<=period:
            raise ValueError("invalid PWM period/high time")
        if mode=="pwm" and not {"period_us","high_us"}<=set(e):
            raise ValueError("PWM requires period_us and high_us")
        out.append((ch,MODES[mode],period,high,ms))
    return out

def run_plan(l,entries):
    l.clear()
    mask=0
    try:
        for ch,mode,period,high,ms in entries:
            for op,v in ((1,mode),(2,period),(3,high),(4,ms)):
                l.request(op,ch,v)
            if l.config(ch)!={"mode":mode,"period_us":period,"high_us":high,"duration_ms":ms}:
                raise RuntimeError("configuration readback mismatch")
            mask|=1<<ch
        if l.request(5,0,mask)!=mask:
            raise RuntimeError("start mask acknowledgement mismatch")
        begin=time.monotonic()
        initial=l.state()
        print(json.dumps({"event":"started","mask":mask,"state":initial}),flush=True)
        deadline=begin+max(e[4] for e in entries)/1000+.35
        observed=initial["running_mask"]
        while time.monotonic()<deadline:
            s=l.state()
            if s["running_mask"]&~mask or s["output_mask"]&~mask:
                raise RuntimeError("unexpected channel active")
            observed|=s["running_mask"]
            if not s["running_mask"]:
                if s["output_mask"] or observed!=mask:
                    raise RuntimeError("unexpected final state")
                print(json.dumps({"result":"PLAN_PASS","mask":mask,"observed":observed,
                                  "elapsed_s":round(time.monotonic()-begin,6),"final":s}),flush=True)
                return
            time.sleep(.001)
        raise RuntimeError("hardware duration exceeded")
    finally:
        l.clear()

def reject(l,op,ch,v,code):
    try: l.request(op,ch,v)
    except Rejected as e:
        if e.code==code:return
        raise
    raise RuntimeError("expected rejection was not returned")

def selftest(l,flag):
    isolated(flag)
    l.clear()
    try:
        for ch in range(8):l.request(1,ch,0)
        reject(l,5,0,255,3)
        reject(l,1,0,3,1)
        reject(l,2,0,19,1)
        reject(l,3,0,20001,1)
        reject(l,4,0,3001,1)
        reject(l,5,0,256,1)
        rng=random.Random(7020)
        t=time.monotonic()
        for i in range(10000):
            v=rng.getrandbits(24)
            if l.request(9,i%8,v)!=(v^0x5ac39e):
                raise RuntimeError("echo mismatch")
        elapsed=time.monotonic()-t
        print(json.dumps({"result":"ECHO_PASS","transactions":10000,"errors":0,"elapsed_s":elapsed}),flush=True)
        for ch in range(8):
            l.request(1,ch,1);l.request(4,ch,300)
            l.request(5,0,1<<ch)
            s=l.state()
            if s["running_mask"]!=1<<ch or s["output_mask"]!=1<<ch:
                raise RuntimeError("independent channel mismatch")
            reject(l,5,0,1<<ch,2)
            l.request(6,0,1<<ch)
            if l.state()["running_mask"] or l.state()["output_mask"]:
                raise RuntimeError("selective stop failed")
        print("8_CHANNEL_INDEPENDENT_PASS",flush=True)
        run_plan(l,[(c,1,1000,0,100+20*c) for c in range(8)])
        run_plan(l,[(c,2,1000+100*c,250+20*c,150) for c in range(8)])
        print("PERIPH_SELFTEST_PASS",flush=True)
    finally:l.clear()

def describe():
    print(json.dumps({"schema":SCHEMA,"profile":"periph","id":"0x50455231",
       "channels":[{"channel":i,"out":{"j10":3+2*i,"pin":OUT_PINS[i]},
                    "in":{"j10":4+2*i,"pin":IN_PINS[i]}} for i in range(8)],
       "modes":MODES,"max_duration_ms":3000,"period_us":[20,20000]},indent=2))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["describe","verify","status","load","switch","run","selftest","stop"])
    p.add_argument("--profile",choices=tuple(base.PROFILES),default="periph")
    p.add_argument("--plan")
    p.add_argument("--confirm-isolated",action="store_true")
    a=p.parse_args()
    if a.command=="describe":describe();return
    with base.lock():
        if a.command=="verify":
            base.verify(a.profile);print("FIRMWARE_HASH_PASS="+a.profile);return
        if a.command in ("load","switch"):
            base.program(a.profile,a.confirm_isolated,a.command=="switch");return
        if a.command=="status":
            base.status()
            if not base.OVERLAY.exists():return
            print("PROFILE="+base.active_profile())
            if base.active_profile()!="periph":return
        with link() as l:
            if a.command=="status":print(json.dumps(l.state()))
            elif a.command=="stop":l.clear();print("GLOBAL_STOP_PASS")
            elif a.command=="selftest":selftest(l,a.confirm_isolated)
            elif a.command=="run":
                isolated(a.confirm_isolated)
                if not a.plan:raise ValueError("--plan is required")
                run_plan(l,validate_plan(json.loads(Path(a.plan).read_text())))
if __name__=="__main__":
    try:main()
    except Exception as e:
        print("FAIL: "+str(e),file=sys.stderr)
        sys.exit(1)
