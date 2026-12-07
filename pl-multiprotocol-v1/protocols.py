#!/usr/bin/env python3
"""Bounded serial waveform compiler for the MUT1 PL engine.
All compile functions are pure. Four roles: SCK/SCL=0, TX/MOSI/SDA=1, RX/MISO=2, CS/DE=3.
"""
from dataclasses import dataclass
import math

FCLK=100_000_000
MAX_WORDS=512
@dataclass(frozen=True)
class Program:
    divider:int
    wait_mask:int
    wait_value:int
    mode:int
    words:tuple
    def __post_init__(self):
        if not 1<=self.divider<=65535 or not 1<=len(self.words)<=MAX_WORDS:
            raise ValueError("program size/divider")
        if any(type(w)!=int or not 0<=w<1<<20 or not ((w>>8)&1023) for w in self.words):
            raise ValueError("instruction")
        if sum(((w>>8)&1023)*self.divider for w in self.words)>9_500_000:
            raise ValueError("nominal execution >95 ms")
    @property
    def sample_count(self):return sum(bool(w&(1<<18)) for w in self.words)

def step(ticks,drive=0,levels=0,sample=False,wait=False):
    if not 1<=ticks<=1023 or not 0<=drive<16 or not 0<=levels<16:raise ValueError("step")
    return (int(wait)<<19)|(int(sample)<<18)|(ticks<<8)|(drive<<4)|levels

def rate_div(rate,lo,hi):
    if type(rate)!=int or not lo<=rate<=hi:raise ValueError("rate")
    d=round(FCLK/(2*rate))
    if not 1<=d<=65535:raise ValueError("divider")
    return d

def spi(data,hz=100000,mode=0):
    data=bytes(data)
    if not 1<=len(data)<=31 or type(mode)!=int or not 0<=mode<=3:raise ValueError("SPI length/mode")
    d=rate_div(hz,1000,2_000_000)
    cpol=mode>>1;cpha=mode&1;drive=0b1011
    w=[step(1,drive,cpol|8),step(1,drive,cpol)]
    for b in data:
        for n in range(7,-1,-1):
            v=((b>>n)&1)<<1
            w.append(step(1,drive,v|(cpol^cpha)))
            w.append(step(1,drive,v|(cpol^cpha^1),True))
    w.append(step(1,drive,cpol));w.append(step(1,drive,cpol|8))
    return Program(d,0,0,0,tuple(w))

def bits_to_bytes(samples,role=2,lsb=False):
    if len(samples)%8:raise ValueError("unaligned samples")
    out=[]
    for i in range(0,len(samples),8):
        bits=[(v>>role)&1 for v in samples[i:i+8]]
        out.append(sum(b<<(k if lsb else 7-k) for k,b in enumerate(bits)))
    return bytes(out)

def uart_tx(data,baud=115200,rs485=False):
    data=bytes(data)
    if not 1<=len(data)<=48:raise ValueError("UART length")
    d=rate_div(baud,1200,1_000_000);en=2|(8 if rs485 else 0);de=8 if rs485 else 0
    w=[step(2,en,2|de)]
    for b in data:
        for bit in [0]+[(b>>i)&1 for i in range(8)]+[1]:
            w.append(step(2,en,(bit<<1)|de,True))
    w.append(step(2,en,2))
    return Program(d,0,0,0,tuple(w))

def uart_rx(baud=115200):
    d=rate_div(baud,1200,1_000_000)
    # Wait for RX low for half a bit (start validation), then sample 8 bits + stop.
    return Program(d,4,0,0,tuple([step(1,wait=True)]+[step(2,sample=True) for _ in range(9)]))

def decode_uart_tx_loop(samples):
    if len(samples)%10:raise ValueError("UART samples")
    out=[]
    for i in range(0,len(samples),10):
        b=[(s>>2)&1 for s in samples[i:i+10]]
        if b[0]!=0 or b[9]!=1:raise ValueError("UART framing")
        out.append(sum(b[j+1]<<j for j in range(8)))
    return bytes(out)

def decode_uart_rx(samples):
    if len(samples)!=9 or not (samples[-1]&4):raise ValueError("UART stop")
    return bits_to_bytes(samples[:8],2,True)

def i2c(address,write=b"",read=0,hz=100000):
    """Single-master basic write/read/repeated-start waveform.
    ACK/NACK sampled; no physical use until external bus and abort semantics validated.
    """
    if type(address)!=int or not 8<=address<=119 or type(read)!=int or not 0<=read<=12:
        raise ValueError("I2C address/read")
    write=bytes(write)
    if len(write)>12 or not(write or read):raise ValueError("I2C transfer length")
    d=rate_div(hz,1000,400000);w=[];ack=[];read_idx=[];sample_index=0
    def s(en,t=1,sample=False,wait=False):
        nonlocal sample_index
        w.append(step(t,en,0,sample,wait))
        if sample:sample_index+=1
    def start():
        s(0,wait=True);s(2,wait=True);s(3)
    def bit(v,sample=False):
        s(1|(0 if v else 2));s(0 if v else 2,sample=sample,wait=True)
    def send(b):
        for i in range(7,-1,-1):bit((b>>i)&1)
        ack.append(sample_index);bit(1,True)
    start()
    if write:
        send(address<<1)
        for b in write:send(b)
    if read:
        if write:s(1);start()
        send((address<<1)|1)
        for j in range(read):
            for i in range(8):
                read_idx.append(sample_index);bit(1,True)
            bit(0 if j<read-1 else 1)
    s(3);s(2,wait=True);s(0,wait=True)
    return Program(d,1,1,2,tuple(w)),tuple(ack),tuple(read_idx)

def decode_i2c(samples,ack,read_idx):
    if any(samples[i]&2 for i in ack):raise RuntimeError("I2C NACK (no responder in dry-run model)")
    return bits_to_bytes([samples[i] for i in read_idx],1)

def mcp3208_command(channel):
    if type(channel)!=int or not 0<=channel<8:raise ValueError("ADC channel")
    return bytes([6|(channel>>2),(channel&3)<<6,0])
def mcp3208_decode(rx):
    if len(rx)!=3:raise ValueError("ADC response")
    return ((rx[1]&15)<<8)|rx[2]

class MCP2515:
    """Classical CAN controller adapter. Only isolated controller loopback, never normal bus mode."""
    def __init__(self,transfer):self.transfer=transfer
    def read(self,addr,n=1):
        return bytes(self.transfer(bytes([3,addr])+bytes(n)))[2:]
    def write(self,addr,data):
        self.transfer(bytes([2,addr])+bytes(data))
    def mode(self,value):
        if value not in (0x80,0x40):raise ValueError("only config/loopback permitted")
        self.write(0x0f,[value])
        import time
        for _ in range(30):
            if self.read(0x0e)[0]&0xe0==value:return
            time.sleep(.002)
        raise RuntimeError("CAN mode timeout")
    def loopback(self,can_id,payload):
        payload=bytes(payload)
        if type(can_id)!=int or not 0<=can_id<=0x7ff or len(payload)>8:raise ValueError("CAN standard frame")
        import time
        self.transfer(b"\xc0");time.sleep(.01);self.mode(0x80)
        # 16 MHz oscillator, 500 kbit/s: 16 TQ, 81.25% sample point.
        self.write(0x28,[2,0xb4,0]);self.write(0x60,[0x60]);self.write(0x2c,[0])
        self.mode(0x40)
        try:
            self.write(0x31,[can_id>>3,(can_id&7)<<5,0,0,len(payload)]+list(payload))
            self.transfer(b"\x81")
            for _ in range(50):
                if self.read(0x2c)[0]&1:break
                time.sleep(.002)
            else:raise RuntimeError("CAN loopback timeout")
            r=self.read(0x61,5+len(payload))
            got_id=(r[0]<<3)|(r[1]>>5);got=r[5:5+(r[4]&15)]
            if got_id!=can_id or got!=payload:raise RuntimeError("CAN frame mismatch")
            return {"id":got_id,"data":got.hex(),"mode":"controller-loopback"}
        finally:self.mode(0x80)
