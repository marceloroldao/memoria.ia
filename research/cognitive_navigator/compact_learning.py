"""M4.3 compact blocks: lossless evidence, same learner and canonical event chain."""
from hashlib import sha256
from struct import Struct
from .incremental_learning import K, ZERO, batch, digest, enc, restore, seal, state, step, unseal
from .bench_learning_scale import genesis
import json

HEADER=Struct(">4sQH32s")
EVENT=Struct(">QH")
MAGIC=b"MCB1"
FORMAT=b"mcn-compact-learning-v1"

def pack_block(index,prev,events):
    if type(index) is not int or index<0 or not 1<=len(events)<=K:
        raise ValueError("invalid block")
    body=bytearray(HEADER.pack(MAGIC,index,len(events),bytes.fromhex(prev)))
    for t,y,bits in events:
        if type(t) is not int or not 0<=t<2**64 or type(y) is not int or y not in (0,1) or len(bits)!=5:
            raise ValueError("invalid event")
        code=0
        for v in bits:
            if v is not None and (type(v) is not int or v not in (0,1)): raise ValueError("invalid bit")
            code=3*code+(2 if v is None else v)
        body.extend(EVENT.pack(t,2*code+y))
    return bytes(body)+sha256(body).digest()

def unpack_block(raw,index):
    if raw is None or len(raw)<HEADER.size+EVENT.size+32: raise ValueError("missing/truncated block")
    body,check=raw[:-32],raw[-32:]
    if sha256(body).digest()!=check: raise ValueError("block checksum")
    magic,i,n,prev=HEADER.unpack_from(body)
    if magic!=MAGIC or i!=index or not 1<=n<=K or len(body)!=HEADER.size+n*EVENT.size:
        raise ValueError("invalid block header")
    events=[]
    for t,code in EVENT.iter_unpack(body[HEADER.size:]):
        if code>=2*3**5: raise ValueError("invalid sensor code")
        y=code%2; code//=2; bits=[]
        for _ in range(5):
            code,v=divmod(code,3); bits.append(None if v==2 else v)
        events.append([t,y,bits[::-1]])
    return prev.hex(),events

def apply(n,events,chain,last):
    for e in events:
        if e[0]<=last: raise ValueError("nonmonotonic evidence")
        step(n,e); chain=digest([chain,e]); last=e[0]
    return chain,last

class CompactJournal:
    def __init__(self,db,historical=None):
        self.db=db; self.replayed=0
        if historical is not None:
            if db.get("head") is not None or db.size!=0 or db.last_sequence!=0: raise ValueError("not empty")
            n=genesis(historical)
            batch(db,[("format",FORMAT),("genesis-evidence",seal(historical)),
                      ("cp:0",seal([0,ZERO,-1,state(n)])),("head",seal([0,0,ZERO,-1]))])
        if db.get("format")!=FORMAT: raise ValueError("wrong format")
        self.head=unseal(db.get("head"))
        end,cut,h,last=self.head
        if type(end) is not int or type(cut) is not int or cut<0 or cut%K or not 0<=end-cut<K:
            raise ValueError("invalid cursor")
        pos,chain,t,s=unseal(db.get(f"cp:{cut}"))
        if pos!=cut: raise ValueError("checkpoint mismatch")
        self.n=restore(s)
        if end>cut:
            prev,events=unpack_block(db.get(f"b:{cut//K}"),cut//K)
            if prev!=chain or len(events)!=end-cut: raise ValueError("tail mismatch")
            chain,t=apply(self.n,events,chain,t); self.replayed=len(events)
        if chain!=h or t!=last: raise ValueError("head mismatch")

    def append_group(self,events):
        end,cut,h,last=self.head
        if not 1<=len(events)<=K: raise ValueError("invalid group")
        n=restore(json.loads(enc(state(self.n))))
        offset=end%K; index=end//K
        if offset:
            prev,prefix=unpack_block(self.db.get(f"b:{index}"),index)
            if len(prefix)!=offset: raise ValueError("invalid prefix")
            check=prev
            for e in prefix: check=digest([check,e])
            if check!=h: raise ValueError("prefix chain")
        else: prev,prefix=h,[]
        if offset+len(events)>K: raise ValueError("split at block boundary")
        chain,t=apply(n,events,h,last)
        end+=len(events)
        items=[(f"b:{index}",pack_block(index,prev,prefix+list(events)))]
        if end%K==0:
            cut=end; items.append((f"cp:{cut}",seal([cut,chain,t,state(n)])))
        head=[end,cut,chain,t]; items.append(("head",seal(head)))
        batch(self.db,items); self.n=n; self.head=head

    def audit(self):
        historical=unseal(self.db.get("genesis-evidence"))
        n=genesis(historical)
        if enc([0,ZERO,-1,state(n)])!=enc(unseal(self.db.get("cp:0"))): raise ValueError("genesis mismatch")
        end,cut,expected,last=self.head; chain=ZERO; t=-1
        for index in range((end+K-1)//K):
            prev,events=unpack_block(self.db.get(f"b:{index}"),index)
            if prev!=chain or len(events)!=min(K,end-index*K): raise ValueError("history mismatch")
            chain,t=apply(n,events,chain,t)
            pos=(index+1)*K
            if pos<=end and enc([pos,chain,t,state(n)])!=enc(unseal(self.db.get(f"cp:{pos}"))):
                raise ValueError("checkpoint audit mismatch")
        if chain!=expected or t!=last or enc(state(n))!=enc(state(self.n)): raise ValueError("audit mismatch")
