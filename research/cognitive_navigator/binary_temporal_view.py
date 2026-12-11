"""Canonical binary metadata, same independent strict coverage and HMAC trust.

Fixed little-endian integers; 20-byte identity digests; UTF-8 strings; ordinal
postings. Decoder invokes the SAME canonical trajectory and membership gate
as JSON. No pickle, native struct padding, or executable deserialization.
"""
import struct
from .persisted_temporal_view import PersistedTemporalView,validate_scopes
from .atomic_snapshots import AtomicSnapshotPersistence,MAX_BYTES
from .anchored_temporal_view import AnchoredTemporalView,sign
from .property_witnesses import MAX_OBSERVATIONS
from .temporal_raw_view import StaleRawView

FORMAT="mcn-temporal-binary-v1"
MAGIC=b"MCNTB1\0\0"
def u32(n):return struct.pack("<I",n)
def u64(n):return struct.pack("<Q",n)
def string(s):
    b=s.encode("utf-8");return u32(len(b))+b
def digest(s,prefix):
    if not s.startswith(prefix) or len(s)!=len(prefix)+40:raise ValueError("invalid identity")
    v=bytes.fromhex(s[len(prefix):])
    if s!=prefix+v.hex():raise ValueError("noncanonical identity")
    return v

def encode_binary(view):
    view.assert_fresh()
    out=bytearray(MAGIC)
    out.extend(struct.pack("<QQQI",*view._stamp,len(view._scopes)))
    for hierarchy,(rows,_,postings,_) in sorted(view._scopes.items()):
        out.extend(string(hierarchy));out.extend(u32(len(rows)))
        ordered=sorted(rows.values(),key=lambda t:t.trajectory_id)
        ordinal={t.trajectory_id:i for i,t in enumerate(ordered)}
        for t in ordered:
            out.extend(digest(t.trajectory_id,"trajectory:"))
            out.extend(digest(t.observation_id,"structural-event:"))
            out.extend(string(t.source_id));out.extend(u64(t.sequence));out.extend(u32(len(t.addresses)))
            out.extend(struct.pack("<"+"Q"*len(t.addresses),*t.addresses))
        out.extend(u32(len(postings)))
        for a,p in sorted(postings.items()):
            out.extend(u64(a));out.extend(u32(len(p)))
            out.extend(struct.pack("<"+"I"*len(p),*(ordinal[tid] for _,tid in p)))
    if len(out)>MAX_BYTES:raise ValueError("binary checkpoint size")
    return bytes(out)

class Reader:
    def __init__(self,data):
        if not isinstance(data,bytes) or len(data)>MAX_BYTES:raise ValueError("binary checkpoint size")
        self.data=data;self.pos=0
    def take(self,n):
        if n<0 or n>len(self.data)-self.pos:raise ValueError("truncated binary checkpoint")
        start=self.pos;self.pos+=n;return self.data[start:self.pos]
    def unpack(self,fmt):
        n=struct.calcsize(fmt)
        if n>len(self.data)-self.pos:raise ValueError("truncated binary checkpoint")
        result=struct.unpack_from(fmt,self.data,self.pos);self.pos+=n;return result
    def number(self):return self.unpack("<I")[0]
    def string(self):return self.take(self.number()).decode("utf-8")
    def array(self,n,kind,width):
        if not n or n>(len(self.data)-self.pos)//width:raise ValueError("invalid binary array length")
        return self.unpack("<"+str(n)+kind)

def decode_binary(payload,target):
    r=Reader(payload)
    if r.take(len(MAGIC))!=MAGIC:raise ValueError("binary checkpoint format")
    count,last,durable,nscopes=r.unpack("<QQQI")
    if (count,last,durable)!=tuple(target):raise StaleRawView("checkpoint raw stamp mismatch")
    if count>MAX_OBSERVATIONS or nscopes>count:raise ValueError("binary scope count")
    scopes=[];remaining=count
    for _ in range(nscopes):
        hierarchy=r.string();n=r.number()
        if not 1<=n<=remaining:raise ValueError("binary row count")
        remaining-=n;entries=[]
        for _ in range(n):
            tid="trajectory:"+r.take(20).hex();oid="structural-event:"+r.take(20).hex()
            source=r.string();seq=r.unpack("<Q")[0]
            addresses=r.array(r.number(),"Q",8)
            entries.append((tid,oid,source,seq,addresses))
        np=r.number()
        if np>sum(len(e[4]) for e in entries):raise ValueError("binary posting count")
        postings=[]
        for _ in range(np):
            address=r.unpack("<Q")[0];m=r.number()
            if not 1<=m<=n:raise ValueError("binary ordinal count")
            postings.append((address,r.array(m,"I",4)))
        scopes.append((hierarchy,entries,postings))
    if remaining or r.pos!=len(payload):raise ValueError("incomplete or trailing binary data")
    return validate_scopes(scopes,target)

class BinaryPersistedTemporalView(PersistedTemporalView):
    def __init__(self,root):self.persistence=AtomicSnapshotPersistence(root,namespace=FORMAT)
    def _encode(self,view):return encode_binary(view)
    def _decode(self,payload,target):return decode_binary(payload,target)

class SingleReadAnchoredView(AnchoredTemporalView):
    """Same JSON anchor format; only suffix replay implementation changes."""
    def _replay(self,view,body,target):
        def verify(suffix,actual_target):
            if actual_target!=target:raise StaleRawView("journal changed during restore")
            self._verify_suffix(view.raw,body,suffix,target)
        stats=view._refresh(verify)
        return stats,stats["raw_reads"]

class BinaryAnchoredView(SingleReadAnchoredView):
    def __init__(self,root,key):
        self.checkpoints=BinaryPersistedTemporalView(root)
        self._key=key
        sign(key,{})
