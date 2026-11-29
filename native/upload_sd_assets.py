"""Upload exactly the licensed 2x chess atlas; verify SD readback CRC."""
from pathlib import Path
import sys,time,zlib,serial,os
r=Path(__file__).resolve().parent
data=(r/"assets"/"CBURNETT.RG2").read_bytes()
crc=zlib.crc32(data)
assert len(data)==120000
def send(s,line):s.write((line+"\n").encode("ascii"));s.flush()
def wait(s,prefixes,timeout=15):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  line=s.readline().decode("ascii","replace").strip()
  if line.startswith("ASSET_ERR"):raise RuntimeError(line)
  if any(line.startswith(p) for p in prefixes):return line
  if line and line!="PING":print(line,flush=True)
 raise TimeoutError(str(prefixes))
with serial.Serial(port=None,baudrate=115200,timeout=.25,write_timeout=2) as s:
 s.dtr=False;s.rts=False;s.port=os.getenv("CHESS_SERIAL_PORT","COM6");s.open()
 time.sleep(.5);s.reset_input_buffer()
 send(s,"AINFO");print(wait(s,["ASSET_INFO","ASSET_MISSING"],25),flush=True)
 send(s,"ABEGIN");a=wait(s,["ASSET_BEGIN","ASSET_EXISTS"],25)
 if a=="ASSET_BEGIN":
  for off in range(0,len(data),256):
   chunk=data[off:off+256];send(s,f"ADATA {off} "+chunk.hex())
   ack=wait(s,["ASSET_ACK"],6)
   assert int(ack.split()[1])==off+len(chunk),ack
   if off%16384==0:print("SD progress",off+len(chunk),"/",len(data),flush=True)
  send(s,"AEND");print(wait(s,["ASSET_DONE"],50),flush=True)
 send(s,"AINFO");line=wait(s,["ASSET_INFO"],30);print(line,flush=True)
 _,n,c,ready=line.split()
 assert int(n)==len(data) and int(c,16)==crc and ready=="1"
 print("SD_ASSET_VERIFIED",flush=True)
