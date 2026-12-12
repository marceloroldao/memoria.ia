"""M4.4 sparse checkpoints, same compact blocks and exact event chain."""
import json
from .compact_learning import pack_block, unpack_block, apply
from .incremental_learning import K, ZERO, batch, digest, enc, restore, seal, state, unseal
from .bench_learning_scale import genesis
INTERVAL=1024
FORMAT=b"mcn-compact-learning-sparse-1024-v1"
class SparseJournal:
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
        if type(end) is not int or type(cut) is not int or cut<0 or cut%INTERVAL or not 0<=end-cut<INTERVAL:
            raise ValueError("invalid cursor")
        pos,chain,t,s=unseal(db.get(f"cp:{cut}"))
        if pos!=cut: raise ValueError("checkpoint mismatch")
        self.n=restore(s)
        for index in range(cut//K,(end+K-1)//K):
            prev,events=unpack_block(db.get(f"b:{index}"),index)
            if prev!=chain or len(events)!=min(K,end-index*K): raise ValueError("tail mismatch")
            chain,t=apply(self.n,events,chain,t); self.replayed+=len(events)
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
        if end%INTERVAL==0:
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
            if pos<=end and pos%INTERVAL==0 and enc([pos,chain,t,state(n)])!=enc(unseal(self.db.get(f"cp:{pos}"))):
                raise ValueError("checkpoint audit mismatch")
        if chain!=expected or t!=last or enc(state(n))!=enc(state(self.n)): raise ValueError("audit mismatch")
