"""Experimental evidence replay checkpoint for M3.9, isolated from production."""
from hashlib import sha256
import json
from .regime_admission import Navigator, estimate, N

FORMAT='mcn-learning-replay-v1'

def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def state(nav):
    return dict(archive=nav.archive,recent=list(nav.recent),weights=nav.weights,
                block=nav.block,candidate=nav.candidate,scores=nav.scores,
                admissions=nav.admissions,rejected=nav.rejected,proposed=nav.proposed)

def validate(y,bits):
    if type(y) is not int or y not in (0,1) or len(bits)!=N or any(
        b is not None and (type(b) is not int or b not in (0,1)) for b in bits):
        raise ValueError('invalid evidence')

class Learning:
    def __init__(self,historical):
        if len(historical)!=2 or any(len(h)!=96 for h in historical):
            raise ValueError('invalid historical batches')
        self.historical=[]
        for batch in historical:
            rows=[]
            for y,b in batch:
                validate(y,b); rows.append((y,tuple(b)))
            self.historical.append(rows)
        self.nav=Navigator([estimate(h) for h in self.historical],self.historical[1],True)
        self.events=[]
    def observe(self,t,y,bits):
        validate(y,bits)
        if type(t) is not int or t<0 or (self.events and t<=self.events[-1][0]):
            raise ValueError('nonmonotonic feedback')
        bits=tuple(bits)
        p,ps=self.nav.forecast(bits)
        self.nav.observe(t,y,bits,p,ps)
        self.events.append((t,y,bits))
    def dump(self):
        return encode(dict(format=FORMAT,historical=self.historical,events=self.events,
                           state_hash=sha256(encode(state(self.nav))).hexdigest()))
    @classmethod
    def restore(cls,raw):
        record=json.loads(raw)
        if set(record)!={'format','historical','events','state_hash'} or record['format']!=FORMAT:
            raise ValueError('invalid checkpoint format')
        result=cls(record['historical'])
        for event in record['events']: result.observe(*event)
        if result.dump()!=raw:
            raise ValueError('noncanonical checkpoint or state mismatch')
        return result
