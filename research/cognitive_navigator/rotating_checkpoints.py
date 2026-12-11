"""Isolated two-generation checkpoint publication over native BDR snapshots.

Single trusted host writer on a local POSIX filesystem. Manifest replace is
atomic and directory-synced; only owned, derived checkpoint directories may
be pruned. Never touches raw journals. Explicit fallback and optional external
generation/digest floor. No claim of power-loss or adversarial rollback safety.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from .anchored_temporal_view import sign
from .binary_temporal_view import BinaryAnchoredView
from .incremental_raw_view import IncrementalRawView
from .m1 import canonical_json

FORMAT="mcn-rotation-v1"
NAME=re.compile(r"generation-([0-9]{16})-([0-9a-f]{32})")
MAX_MANIFEST=65536

def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def atomic_file(path,data):
    tmp=path.with_name(path.name+".tmp")
    # Dedicated directory, single writer. Interrupted temporary file is
    # discarded only if it is an ordinary file (not a link).
    if tmp.is_symlink() or (tmp.exists() and not tmp.is_file()):raise ValueError("invalid temporary file")
    with tmp.open("wb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path);fsync_dir(path.parent)

def signed(key,body):
    return canonical_json({"body":body,"hmac":sign(key,body)}).encode()

def read_signed(path,key):
    if path.is_symlink() or not path.is_file():raise ValueError("invalid signed file")
    if path.stat().st_size>MAX_MANIFEST:raise ValueError("manifest cap")
    raw=path.read_bytes();obj=json.loads(raw)
    if set(obj)!={"body","hmac"} or canonical_json(obj).encode()!=raw or not isinstance(obj["hmac"],str) or not hmac.compare_digest(sign(key,obj["body"]),obj["hmac"]):
        raise ValueError("invalid signed manifest")
    return obj["body"],hashlib.sha256(raw).hexdigest()

class Rotation:
    def __init__(self,root,key):
        sign(key,{})
        self.root=Path(root);self.key=key
        if self.root.is_symlink():raise ValueError("unsafe rotation root")
        self.root.mkdir(parents=True,exist_ok=True)
        self.owner_path=self.root/"owner.json";self.manifest=self.root/"current.json"
        if not self.owner_path.exists():
            if any(self.root.iterdir()):raise ValueError("rotation root must be dedicated and empty")
            atomic_file(self.owner_path,signed(key,{"format":FORMAT,"owner":uuid.uuid4().hex}))
            fsync_dir(self.root.parent)
        body,_=read_signed(self.owner_path,key)
        if set(body)!={"format","owner"} or body["format"]!=FORMAT or not re.fullmatch("[0-9a-f]{32}",body["owner"]):
            raise ValueError("invalid rotation owner")
        self.owner=body["owner"]

    def _state(self):
        if not self.manifest.exists() and not self.manifest.is_symlink():return None,None
        b,d=read_signed(self.manifest,self.key)
        if set(b)!={"format","owner","generation","current","previous"} or b["format"]!=FORMAT or b["owner"]!=self.owner:
            raise ValueError("invalid rotation manifest")
        g=b["generation"]
        if type(g) is not int or not 1<=g<10**16:raise ValueError("invalid generation")
        for field,expected in (("current",g),("previous",g-1)):
            e=b[field]
            if field=="previous" and g==1:
                if e is not None:raise ValueError("unexpected predecessor")
                continue
            if not isinstance(e,dict) or set(e)!={"directory","anchor"}:raise ValueError("invalid generation entry")
            match=NAME.fullmatch(e["directory"])
            if not match or int(match.group(1))!=expected:raise ValueError("generation directory mismatch")
        return b,d

    def _owned(self,directory):
        path=self.root/directory
        if not NAME.fullmatch(directory) or path.is_symlink() or not path.is_dir():raise ValueError("invalid checkpoint directory")
        body,_=read_signed(path/"owner.json",self.key)
        if body!={"format":FORMAT,"owner":self.owner,"directory":directory}:raise ValueError("checkpoint ownership mismatch")
        return path

    def _open_entry(self,raw,entry):
        path=self._owned(entry["directory"])
        return BinaryAnchoredView(path/"bdr",self.key).reopen(raw,entry["anchor"])

    def recover(self,raw,*,floor=None,previous=False):
        state,digest=self._state()
        if state is None:raise ValueError("no published checkpoint")
        g=state["generation"]
        if floor is not None:
            if set(floor)!={"generation","digest","owner"} or floor["owner"]!=self.owner or type(floor["generation"]) is not int:
                raise ValueError("invalid external floor")
            if g<floor["generation"] or (g==floor["generation"] and digest!=floor["digest"]):
                raise ValueError("manifest rollback detected")
        entry=state["previous"] if previous else state["current"]
        if entry is None:raise ValueError("no retained predecessor")
        # An explicit previous request still replays to current raw head.
        # No silent fallback on corrupted current checkpoint.
        view,stats=self._open_entry(raw,entry)
        return view,{**stats,"manifest_generation":g,"checkpoint_generation":g-1 if previous else g,
                     "explicit_fallback":previous,"floor":{"generation":g,"digest":digest,"owner":self.owner}}

    def prune(self):
        state,_=self._state()
        keep=set() if state is None else {e["directory"] for e in (state["current"],state["previous"]) if e}
        removed=[];unowned=[]
        for path in sorted(self.root.iterdir()):
            if path.name in keep or not NAME.fullmatch(path.name):continue
            try:self._owned(path.name)
            except (ValueError,OSError):unowned.append(path.name);continue
            # Only derived directory with signed ownership; never follow links.
            if any(p.is_symlink() for p in path.rglob("*")):unowned.append(path.name);continue
            shutil.rmtree(path);removed.append(path.name)
        if removed:fsync_dir(self.root)
        return {"removed":removed,"unowned":unowned}

    def publish(self,raw,view,*,floor=None,hook=None):
        state,_=self._state()
        if state is None and floor is not None:raise ValueError("published manifest missing")
        if state is not None:
            # Verify existing current checkpoint against live raw extension
            # before using it as predecessor. Reject rollback/fork.
            self.recover(raw,floor=floor)
            old=state["current"]["anchor"]["body"]
            if old["stamp"]==list(view._stamp) and old["head"]==raw.commitment.hex():
                view.assert_fresh()
                _,stats=self.recover(raw,floor=floor)
                return {"changed":False,"floor":stats["floor"],"prune":self.prune()}
        g=1 if state is None else state["generation"]+1
        if g>=10**16:raise ValueError("generation overflow")
        name=f"generation-{g:016d}-{uuid.uuid4().hex}"
        path=self.root/name;path.mkdir()
        atomic_file(path/"owner.json",signed(self.key,{"format":FORMAT,"owner":self.owner,"directory":name}))
        fsync_dir(self.root)
        cp=BinaryAnchoredView(path/"bdr",self.key)
        anchor,_=cp.seal(raw,view)
        # Native BDR closed after seal. Sync all derived directory entries
        # before manifest publication; no dependence on unconfirmed payload.
        for parent,dirs,files in os.walk(path,topdown=False):
            for file in files:
                with open(Path(parent)/file,"rb") as f:os.fsync(f.fileno())
            fsync_dir(parent)
        if hook:hook("before_publish")
        view.assert_fresh()
        body={"format":FORMAT,"owner":self.owner,"generation":g,"current":{"directory":name,"anchor":anchor},
              "previous":state["current"] if state else None}
        data=signed(self.key,body)
        atomic_file(self.manifest,data)
        if hook:hook("after_publish")
        result=self.prune()
        return {"changed":True,"floor":{"generation":g,"digest":hashlib.sha256(data).hexdigest(),"owner":self.owner},"prune":result}
