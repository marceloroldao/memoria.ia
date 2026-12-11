"""Bounded structural transfer via explicitly approved lexical role bindings.

Induces a reusable schema from an existing family, not a new target procedure.
Question matching binds role slots deterministically. Authorization of target
vocabulary is external; this is not semantic discovery or open-domain transfer.
"""
import json
from memoria_resolutiva.textual import tokenize
from .m1 import canonical_json
from .procedure_family import validate_family, replay
from .skill_library import signature

FORMAT="mcn-transfer-v1"
ROLES=("subject","intermediate","property","relation")
def _word(s):
    if not isinstance(s,str) or tokenize(s)!=[s] or s.startswith(("$","@")):
        raise ValueError("invalid role word")
    return s

def abstract(family,source_roles):
    validate_family(family)
    if set(source_roles)!=set(ROLES):raise ValueError("invalid roles")
    values=[_word(source_roles[k]) for k in ROLES]
    if len(set(values))!=len(values):raise ValueError("duplicate roles")
    if not set(values)<=set(family["question_tokens"]):raise ValueError("missing question role")
    replacement={v:"@"+k for k,v in source_roles.items()}
    def convert(words):return [replacement.get(w,w) for w in words]
    return {"format":FORMAT,"source_roles":dict(source_roles),
            "question":convert(family["question_tokens"]),
            "stages":[convert(tokenize(s)) for s in family["stages"]],
            "alternatives":[[convert(t) for t in a] for a in family["alternatives"]],
            "output":family["output"]}

def instantiate(schema,bindings):
    if schema.get("format")!=FORMAT or set(bindings)!=set(ROLES):
        raise ValueError("invalid schema or bindings")
    values=[_word(bindings[k]) for k in ROLES]
    if len(set(values))!=len(values):raise ValueError("duplicate bindings")
    # No binding may collide with fixed grammar in the abstract procedure.
    literals=set(schema["question"])
    for s in schema["stages"]:literals.update(s)
    for a in schema["alternatives"]:
        for t in a:literals.update(t)
    if set(values)&literals:raise ValueError("binding collides with grammar")
    def convert(words):
        return [bindings[w[1:]] if w.startswith("@") else w for w in words]
    return validate_family({"format":"mcn-procedure-family-v1","question_tokens":convert(schema["question"]),
        "stages":[" ".join(convert(s)) for s in schema["stages"]],
        "alternatives":[[list(t) for t in sorted({tuple(convert(t)) for t in a})] for a in schema["alternatives"]],
        "output":schema["output"]})

def bind_question(schema,question):
    q=signature(question);pattern=schema["question"]
    if len(q)!=len(pattern):return None
    bound={}
    for p,w in zip(pattern,q):
        if p.startswith("@"):
            k=p[1:]
            if k in bound and bound[k]!=w:return None
            bound[k]=w
        elif p!=w:return None
    try:instantiate(schema,bound)
    except ValueError:return None
    return bound

class TransferRouter:
    """Host-approved role tuples, never inferred equivalence or automatic admission."""
    def __init__(self,schema,approved):
        self.schema=json.loads(canonical_json(schema))
        # Verify schema by roundtrip of original source roles.
        instantiate(self.schema,self.schema["source_roles"])
        self.approved=set()
        for b in approved:
            instantiate(self.schema,b)
            self.approved.add(tuple(b[k] for k in ROLES))
    def run(self,question,nav,**limits):
        bindings=bind_question(self.schema,question)
        if bindings is None or tuple(bindings[k] for k in ROLES) not in self.approved:
            return {"status":"unresolved","reason":"unapproved_transfer","answer":"","citations":[],"operations":0,"witness_reads":0}
        family=instantiate(self.schema,bindings)
        return {**replay(family,question,nav,**limits),"transfer_bindings":bindings}
