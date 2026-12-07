import tempfile, pathlib, random
from multictl import Registry,ROLES,QUARANTINE
from protocols import *
with tempfile.TemporaryDirectory() as d:
 r=Registry(pathlib.Path(d)/"devices.json")
 for proto in ROLES:r.allocate(proto,proto)
 records=r.load()
 pins=[p for rec in records.values() for p in rec["pins"].values()]
 assert len(pins)==len(set(pins)) and not set(pins)&QUARANTINE
 before=r.path.read_bytes()
 for name,proto,values in [("collision","gpio",[pins[0]]),("blocked","gpio",[35]),("duplicate","spi",[25]*4),("invalid","gpio",[68]),("gpio","gpio",None)]:
  try:r.allocate(name,proto,values)
  except ValueError:pass
  else:raise AssertionError("invalid allocation accepted")
  assert r.path.read_bytes()==before
 for name in list(records):r.release(name)
 assert r.load()=={}
 print("REGISTRY_PASS protocols="+str(len(records))+" unique_pins="+str(len(pins))+" collision/quarantine/atomic")
data=bytes([0,255,0x55,0xa3])
for m in range(4):
 p=spi(data,100000,m)
 assert p.sample_count==len(data)*8
 virtual=[((w&2)<<1) for w in p.words if w&(1<<18)]
 assert bits_to_bytes(virtual)==data
p=uart_tx(data)
assert decode_uart_tx_loop([((w&2)<<1) for w in p.words if w&(1<<18)])==data
p=uart_tx(data,rs485=True);assert all(w&128 for w in p.words) and not p.words[-1]&8
p,ack,ix=i2c(0x50,b"\x10",2)
assert len(ack)==3 and len(ix)==16 and all(not(w&15) for w in p.words)
try:decode_i2c([2]*p.sample_count,ack,ix)
except RuntimeError:pass
else:raise AssertionError("NACK")
assert mcp3208_command(7)==b"\x07\xc0\x00" and mcp3208_decode(b"\x00\x0a\x55")==0xa55
class Model:
 def __init__(self):self.reg=bytearray(256)
 def transfer(self,d):
  r=bytearray(len(d))
  if d[0]==0xc0:self.reg=bytearray(256);self.reg[0xe]=0x80
  elif d[0]==2:
   a=d[1];self.reg[a:a+len(d)-2]=d[2:]
   if a==0xf:self.reg[0xe]=d[2]
  elif d[0]==3:r[2:]=self.reg[d[1]:d[1]+len(d)-2]
  elif d[0]==0x81:
   self.reg[0x61:0x6e]=self.reg[0x31:0x3e];self.reg[0x2c]|=1
  else:raise AssertionError(d)
  return r
res=MCP2515(Model().transfer).loopback(0x123,b"\xaa\x55")
assert res["data"]=="aa55" and res["id"]==0x123
print("PROTOCOL_COMPILER_PASS SPI4 UART RS485 I2C ADC CAN_MODEL")
