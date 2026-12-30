#!/usr/bin/env python3
import struct, zlib, pathlib
class CFB:
 def __init__(self,path):
  self.b=pathlib.Path(path).read_bytes();b=self.b; assert b[:8]==bytes.fromhex('d0cf11e0a1b11ae1')
  self.ss=1<<struct.unpack_from('<H',b,30)[0];self.ms=1<<struct.unpack_from('<H',b,32)[0];self.cut=struct.unpack_from('<I',b,56)[0]
  fatids=list(struct.unpack_from('<109I',b,76));di,n=struct.unpack_from('<II',b,68)
  for _ in range(n):
   z=struct.unpack('<'+'I'*(self.ss//4),self.sec(di));fatids+=z[:-1];di=z[-1]
  self.fat=[]
  for f in fatids:
   if f<0xfffffff0:self.fat+=struct.unpack('<'+'I'*(self.ss//4),self.sec(f))
  d=self.chain(struct.unpack_from('<I',b,48)[0],self.fat,self.sec);self.entries=[]
  for off in range(0,len(d),128):
   e=d[off:off+128];n=struct.unpack_from('<H',e,64)[0];name=e[:n-2].decode('utf-16le',errors='replace') if n else ''
   typ=e[66];left,right,child=struct.unpack_from('<III',e,68);start=struct.unpack_from('<I',e,116)[0];size=struct.unpack_from('<Q',e,120)[0]
   self.entries.append((name,typ,left,right,child,start,size))
  self.mstream=self.chain(self.entries[0][5],self.fat,self.sec)[:self.entries[0][6]]
  s=self.chain(struct.unpack_from('<I',b,60)[0],self.fat,self.sec);self.mfat=struct.unpack('<'+'I'*(len(s)//4),s)
 def sec(self,i):return self.b[(i+1)*self.ss:(i+2)*self.ss]
 def chain(self,i,fat,read):
  ret=[];seen=set()
  while i<0xfffffff0 and i not in seen and i<len(fat):
   ret.append(read(i));seen.add(i);i=fat[i]
  return b''.join(ret)
 def tree(self,i,p=''):
  if i>=len(self.entries):return
  name,typ,l,r,c,start,size=self.entries[i];yield from self.tree(l,p)
  if typ==2:
   read=lambda j:self.mstream[j*self.ms:(j+1)*self.ms]
   yield p+'/'+name,self.chain(start,self.mfat if size<self.cut else self.fat,read if size<self.cut else self.sec)[:size]
  elif typ in (1,5):yield from self.tree(c,p+'/'+name if typ==1 else p)
  yield from self.tree(r,p)
 def streams(self):return dict(self.tree(self.entries[0][4]))
def records(b):
 i=0
 while i+4<=len(b):
  n=struct.unpack_from('<I',b,i)[0];typ=n>>24;n&=0xffffff
  if not n or i+4+n>len(b):raise ValueError(('invalid SchLib record length',i,n,len(b)))
  yield typ,b[i+4:i+4+n];i+=4+n
 if i!=len(b):raise ValueError(('trailing bytes in SchLib record stream',i,len(b)))

def prop(b):
 return dict(x.split('=',1) for x in b.decode('cp1251',errors='replace').rstrip('\0').split('|') if '=' in x)
def aux_payloads(b):
 out={}
 for typ,r in records(b):
  if not typ:continue
  # D0 + u8 key length + key + u32 compressed payload size + zlib stream
  keylen=r[1];key=r[2:2+keylen].decode('ascii',errors='replace');offset=2+keylen+4
  try:payload=zlib.decompress(r[offset:])
  except zlib.error as exc:raise ValueError(('invalid compressed pin data',key)) from exc
  out[key]=payload
 return out

def parse_pin(raw, i):
    # Compact Record 2, library-owned pin (owner index zero). Reject unknown
    # layouts rather than interpreting their fields as coordinates.
    if len(raw) < 27 or raw[:4] != b'\x02\0\0\0':
        raise ValueError(('unsupported pin record layout', raw[:30].hex()))
    part = struct.unpack_from('<h', raw, 5)[0]
    mode = raw[7]
    description_length = raw[12]
    cursor = 13 + description_length
    if cursor + 14 > len(raw):
        raise ValueError(('truncated pin description/coordinates', i))
    formal_type, electrical, flags = raw[cursor:cursor + 3]
    direction = flags & 3
    length, x, y = struct.unpack_from('<hhh', raw, cursor + 3)
    name_index = cursor + 13
    name_length = raw[name_index]
    name_end = name_index + 1 + name_length
    if name_end >= len(raw):
        raise ValueError(('truncated pin name', i))
    name = raw[name_index + 1:name_end].decode('cp1252', errors='strict')
    number_length = raw[name_end]
    number_end = name_end + 1 + number_length
    if number_end > len(raw):
        raise ValueError(('truncated pin designator', i))
    number = raw[name_end + 1:number_end].decode('cp1252', errors='strict')
    dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[direction]
    hot = (x + dx * length, y + dy * length)
    return dict(pin_i=i, part=part, mode=mode, number=number, name=name,
                flags=flags, orientation=direction, length=length, body=[x, y],
                hot=list(hot), electrical=electrical, formal_type=formal_type,
                symbols=raw[8:12].hex(), raw=raw.hex())

def find_symbol_streams(streams):
 out={}
 for k,v in streams.items():
  if not k.endswith('/Data'):continue
  for typ,r in records(v):
   if not typ and r.startswith(b'|RECORD=1|'):
    head=prop(r);ref=head['LibReference']
    if ref in out:raise ValueError(('duplicate source reference',ref))
    out[ref]=(k[:-5],v,head);break
 return out

