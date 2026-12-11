"""Read-only research proposal: bind unseen vocabulary without target allowlist.

The source schema still contains externally labeled roles. Results are explicitly
hypotheses, not admitted facts, approved skills, or production answers.
"""
import json
from .m1 import canonical_json
from .skill_transfer import bind_question,instantiate
from .procedure_family import replay

class ShadowTransfer:
    def __init__(self,schema,*,guarded=True):
        self.schema=json.loads(canonical_json(schema))
        instantiate(self.schema,self.schema["source_roles"])
        self.guarded=bool(guarded)

    def propose(self,question,nav,**limits):
        bindings=bind_question(self.schema,question)
        if bindings is None:
            return {"status":"unresolved","reason":"no_structural_binding","candidate":None,"operations":0}
        family=instantiate(self.schema,bindings)
        result=replay(family,question,nav,strict_candidates=self.guarded,**limits)
        return {"status":"hypothesis" if result["status"]=="citation_checked" else result["status"],
                "reason":result["reason"],"bindings":bindings,"candidate":result,
                "operations":result["operations"],"admitted":False}
