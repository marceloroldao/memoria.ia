"""Explicit domain gate; validation is not a proof of general truth."""
from .compositional_synthesis import SynthesisShadow,valid_inputs
from .induced_goal_procedures import encode,digest

class DomainGate:
    def __init__(self,lib,rows,*,host_approved=False):
        self.shadow=SynthesisShadow(lib,rows,host_approved=host_approved)
        self.domains={(r["label"],len(r["inputs"])) for r in rows}
        self.receipts={}
    def validate(self,label,inputs,allowed,teacher):
        y,reason=self.shadow.predict(label,inputs,allowed)
        if y is None:return {"status":reason}
        key=(label,len(inputs))
        obs=teacher(label,list(inputs))
        if obs is None:return {"status":"teacher_unavailable"}
        if obs.get("label")!=label or obs.get("inputs")!=inputs or not obs.get("origin"):
            return {"status":"invalid_teacher"}
        status="validated_example" if obs.get("output")==y else "conflict"
        receipt={"status":status,"observation":obs,"prediction":y}
        # A conflict is sticky. One matching example cannot erase it.
        if self.receipts.get(key,{}).get("status")!="conflict":self.receipts[key]=receipt
        return receipt
    def predict(self,label,inputs,allowed):
        y,reason=self.shadow.predict(label,inputs,allowed)
        if y is None:return None,reason
        key=(label,len(inputs))
        if self.receipts.get(key,{}).get("status")=="conflict":return None,"domain_conflict"
        if key not in self.domains:
            return None,"unvalidated_arity"
        return y,"observed_arity_shadow"
    def exact_validated(self,label,inputs,allowed):
        # Do not generalize a single new-arity certificate to other inputs.
        if not valid_inputs(inputs) or not set(inputs)<=set(allowed):return None,"invalid_coordinates"
        rec=self.receipts.get((label,len(inputs)),{})
        if rec.get("status")=="validated_example" and rec["observation"]["inputs"]==inputs:
            return list(rec["prediction"]),"exact_validated_shadow"
        return self.predict(label,inputs,allowed)
