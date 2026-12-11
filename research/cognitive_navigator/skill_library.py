"""Read-only deterministic routing over explicitly admitted procedure families.

Exact normalized question aliases only. No fuzzy classification, automatic
admission, semantic equivalence or hidden provider fallback.
"""
import hashlib
import json
from memoria_resolutiva.textual import tokenize
from .m1 import canonical_json
from .procedure_family import validate_family,encode_family,replay

FORMAT="mcn-skill-library-v1"
MAX_SKILLS=64
MAX_ALIASES=16

def signature(question):
    if not isinstance(question,str) or not 0<len(question.encode())<=2048:
        raise ValueError("invalid question")
    words=tokenize(question)
    if not words or len(words)>256:raise ValueError("invalid signature")
    return tuple(words)

def skill_id(family):
    return hashlib.sha256(encode_family(family)).hexdigest()

def build_library(entries):
    """Host supplies approved (family, aliases, provenance) tuples.
    Alias approval is explicit; this function does not establish equivalence.
    """
    skills={}
    for family,aliases,provenance in entries:
        validate_family(family)
        sid=skill_id(family)
        if not isinstance(provenance,str) or not provenance.strip() or len(provenance)>256:
            raise ValueError("invalid admission provenance")
        keys={tuple(family["question_tokens"]),*(signature(q) for q in aliases)}
        if sid in skills:
            old=skills[sid]
            keys.update(map(tuple,old["aliases"]))
            provenance_set=set(old["provenance"])|{provenance}
        else:provenance_set={provenance}
        skills[sid]={"skill_id":sid,"family":family,"aliases":[list(q) for q in sorted(keys)],"provenance":sorted(provenance_set)}
    return validate_library({"format":FORMAT,"skills":[skills[s] for s in sorted(skills)]})

def validate_library(lib):
    if not isinstance(lib,dict) or set(lib)!={"format","skills"} or lib["format"]!=FORMAT:
        raise ValueError("invalid library")
    skills=lib["skills"]
    if not isinstance(skills,list) or not 1<=len(skills)<=MAX_SKILLS:raise ValueError("skill count")
    ids=[]
    for entry in skills:
        if not isinstance(entry,dict) or set(entry)!={"skill_id","family","aliases","provenance"}:raise ValueError("invalid skill")
        family=validate_family(entry["family"])
        sid=skill_id(family)
        if entry["skill_id"]!=sid:raise ValueError("skill checksum")
        ids.append(sid)
        aliases=entry["aliases"]
        if not isinstance(aliases,list) or not 1<=len(aliases)<=MAX_ALIASES:raise ValueError("alias count")
        for q in aliases:
            if not isinstance(q,list) or not q or len(q)>256 or any(not isinstance(w,str) or tokenize(w)!=[w] for w in q):
                raise ValueError("invalid alias")
        if aliases!=sorted(aliases) or len({tuple(q) for q in aliases})!=len(aliases) or family["question_tokens"] not in aliases:
            raise ValueError("noncanonical aliases")
        provenance=entry["provenance"]
        if not isinstance(provenance,list) or not provenance or any(not isinstance(p,str) or not p.strip() or len(p)>256 for p in provenance) or provenance!=sorted(set(provenance)):
            raise ValueError("invalid provenance")
    if ids!=sorted(set(ids)):raise ValueError("noncanonical skills")
    return lib

def encode_library(lib):return canonical_json(validate_library(lib)).encode()
def save_library(persistence,lib):return persistence.store_bytes(encode_library(lib))
def load_library(persistence,receipt):
    raw=persistence.load_bytes(receipt);lib=validate_library(json.loads(raw))
    if encode_library(lib)!=raw:raise ValueError("noncanonical library")
    return lib

class SkillRouter:
    def __init__(self,lib):
        # Freeze a private snapshot; never trust mutable caller-owned dicts.
        self._lib=json.loads(encode_library(lib))
        self._index={}
        for entry in self._lib["skills"]:
            for alias in entry["aliases"]:
                self._index.setdefault(tuple(alias),[]).append(entry)
    def run(self,question,nav,**limits):
        entries=self._index.get(signature(question),[])
        route={"candidate_count":len(entries),"skill_id":None}
        if len(entries)!=1:
            return {"status":"unresolved","reason":"unknown_skill" if not entries else "ambiguous_skill",
                    "answer":"","citations":[],"operations":0,"witness_reads":0,"route":route}
        entry=entries[0];route["skill_id"]=entry["skill_id"]
        # Route aliases to approved original contract, not an inferred new plan.
        canonical=" ".join(entry["family"]["question_tokens"])
        return {**replay(entry["family"],canonical,nav,**limits),"route":route}
