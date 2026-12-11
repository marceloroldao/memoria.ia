"""Opt-in protocol variants; original defaults retained."""
from .goal_navigator import GoalTools,INSTRUCTIONS,SPECS
from .m1 import canonical_json
from .property_r8 import token
from .identity_retention import RetainedIdentityRegistry,HistoryLimit

# Same schema as original; only clarify completion semantics.
EXPLICIT=INSTRUCTIONS.replace(
'Final handles must be copied from successful delivered identity_at/property_at results. No invented values or IDs.',
'Final handles must be copied from delivered identity_at/property_at packets. The DATA status hypothesis, conflict, or unresolved is a valid investigation outcome. A hypothesis is reportable AS a hypothesis, not truth. Select the packet if its tool and coordinates match the goal, including unresolved or conflict.').replace(
'If unable to resolve the goal, return {"final":[]}. Do not answer with natural-language text.',
'Return {"final":[]} only if no delivered packet answers the requested investigation. Never discard a matching packet merely because its DATA status is unresolved, conflict, or hypothesis. For a two-state comparison continue until BOTH requested packets have been obtained, then select both in requested order. Example: after property_at returns handle p1 for sequence 10, call property_at for sequence 30, then return {"final":["p1","p2"]}. Do not answer with natural-language text.')

VOCAB_SPECS={**SPECS,"property_names_at":{"entity":"exact single token","sequence":"integer admission cutoff"}}
VOCABULARY=EXPLICIT.rsplit("Tool schemas: ",1)[0]+"""property_names_at lists exact admitted property identifiers for the named entity and supported direct aliases at the cutoff. It returns labels only, not values or proof of truth. Use it when the natural-language spelling may differ from registered identifiers (e.g. accent differences), before property_at when appropriate or after no_property_evidence if time permits. Never substitute an unrelated property. If the requested property is genuinely absent, investigate it with property_at and select the unresolved packet. Vocabulary discovery has no final handle. Keep the four-round budget in mind.
Tool schemas: """+canonical_json(VOCAB_SPECS)

class TrackingGoalTools(GoalTools):
    def call(self,name,args):
        result=super().call(name,args)
        if "handle" in result:
            self.trace[-1]["delivered_status"]=result["data"]["status"]
            self.trace[-1]["delivered_reason"]=result["data"]["reason"]
        return result

class VocabularyGoalTools(TrackingGoalTools):
    def call(self,name,args):
        if name!="property_names_at":return super().call(name,args)
        if not isinstance(args,dict) or set(args)!={"entity","sequence"}:raise ValueError("invalid vocabulary arguments")
        entity=token(args["entity"]);s=args["sequence"]
        if type(s) is not int or not 0<=s<=self.cutoff:raise ValueError("invalid cutoff")
        rev,rows=self.properties.select(self.hierarchy,s)
        result={"status":"unresolved","reason":"revision_unavailable","property_names":[]}
        if rev is not None:
            try:irev,view=RetainedIdentityRegistry(self.identity).select(self.hierarchy,sequence=s)
            except HistoryLimit:irev,view=None,None
            if irev is not None:
                identity=view.resolve(entity)
                if identity["uncertain"]:
                    result={"status":"unresolved","reason":"identity_uncertain","property_names":[]}
                else:
                    labels={entity,*identity["aliases"]}
                    result={"status":"labels_only","reason":"admitted_property_identifiers_not_truth",
                            "property_names":sorted({r["property"] for r in rows if r["entity"] in labels}),
                            "property_revision":rev.revision_id}
        self.trace.append({"name":name,"args":dict(args),"result":result})
        return result
