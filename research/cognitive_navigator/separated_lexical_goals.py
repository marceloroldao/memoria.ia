"""Opt-in direct typed lexical receipt under uncertain entity identity.

A lexical receipt is not a fact or a claim of complete alias vocabulary.
It allows ONLY an explicitly unresolved property packet, never a value.
Single trusted session; original guarded router remains the baseline.
"""
from copy import deepcopy
from .goal_protocol_v2 import VocabularyGoalTools
from .goal_procedures import fold,select_name
from .adaptive_goal_procedures import AdaptiveRouter
from .property_r8 import token
from .property_witnesses import matches_assertion
from .identity_retention import RetainedIdentityRegistry,HistoryLimit
from .temporal_raw_view import StaleRawView,stamp
from .navigator import NavigationLimit

class SeparatedGoalTools(VocabularyGoalTools):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._partial={}
        self._blocked=set()

    def _coordinates(self,args):
        entity=token(args["entity"]);s=args["sequence"]
        if type(s) is not int or not 0<=s<=self.cutoff:raise ValueError("invalid cutoff")
        return entity,s

    def _states(self,s):
        i,view=RetainedIdentityRegistry(self.identity).select(self.hierarchy,sequence=s)
        p,rows=self.properties.select(self.hierarchy,s)
        if i is None or p is None:raise ValueError("direct_lexical_unconfirmed")
        return i,view,p,rows

    def direct_label(self,args,requested):
        if not isinstance(args,dict) or set(args)!={"entity","sequence"}:raise ValueError("invalid direct label args")
        e,s=self._coordinates(args);token(requested)
        key=(e,s)
        self._partial.pop(key,None)
        self._blocked.add(key)
        def fail(reason):
            self.trace.append({"name":"direct_label_at","args":{**args,"requested":requested},"result":{"status":"unresolved","reason":reason}})
            raise ValueError(reason)
        try:
            self.resolver.view.assert_fresh()
            raw_stamp=stamp(self.resolver.raw)
            i,view,p,rows=self._states(s);identity=view.resolve(e)
            if not identity["uncertain"]:return fail("direct_lexical_unconfirmed")
            direct=[r for r in rows if r["entity"]==e and fold(r["property"])==fold(requested)]
            known={e,*identity["aliases"],*identity["uncertain"]}
            candidates={r["property"] for r in rows if r["entity"] in known and fold(r["property"])==fold(requested)}
            if len(candidates)>1:return fail("ambiguous_vocabulary")
            if not direct or len(direct)>64:return fail("direct_lexical_unconfirmed")
            # Verify every matching direct typed row against canonical raw.
            # No lexical uniqueness claim for unknown/uncertain aliases.
            nav,tids,_=self.resolver.prepare(self.hierarchy,s,64)
            evidence=[]
            for row in direct:
                oid=row["evidence_id"]
                if oid not in tids:return fail("direct_lexical_unconfirmed")
                w=nav.witnesses(tids[oid])
                if not matches_assertion(row,w) or w["sequence"]>p.sequence:return fail("direct_lexical_unconfirmed")
                evidence.append({"observation_id":oid,"source_sha256":w["source_sha256"]})
            # For this controlled grammar reject any unclassified occurrence of
            # the direct entity. Alias coverage is explicitly NOT asserted.
            by_id={r["evidence_id"]:r for r in rows if r["entity"]==e}
            hits=nav.refine_text(e)
            if hits["status"]=="bounded":return fail("direct_lexical_unconfirmed")
            verified={w["observation_id"] for w in evidence}
            for hit in hits["matches"]:
                oid=nav._rows[hit["trajectory_id"]].observation_id
                row=by_id.get(oid)
                if row is None:return fail("direct_lexical_unconfirmed")
                if oid in verified:continue
                if len(verified)>=64:return fail("direct_lexical_unconfirmed")
                w=nav.witnesses(tids[oid])
                if not matches_assertion(row,w) or w["sequence"]>p.sequence:return fail("direct_lexical_unconfirmed")
                verified.add(oid)
            self.resolver.view.assert_fresh()
            ci,cv,cp,_=self._states(s)
            if (ci.revision_id,cp.revision_id)!=(i.revision_id,p.revision_id) or stamp(self.resolver.raw)!=raw_stamp or not cv.resolve(e)["uncertain"]:
                return fail("direct_lexical_unconfirmed")
            label=direct[0]["property"]
            receipt={"status":"direct_typed_label_only","scope":self.hierarchy,"entity":e,"sequence":s,
                "requested":requested,"property":label,"identity_revision":i.revision_id,"property_revision":p.revision_id,
                "identity_uncertain":True,"alias_coverage_complete":False,"truth_verified":False,"raw_stamp":list(raw_stamp),
                "evidence":sorted(evidence,key=lambda x:x["observation_id"])}
            self._partial[key]=deepcopy(receipt)
            self._blocked.discard(key)
            self.trace.append({"name":"direct_label_at","args":{**args,"requested":requested},"result":deepcopy(receipt)})
            return label
        except (StaleRawView,HistoryLimit,NavigationLimit,KeyError):
            return fail("direct_lexical_unconfirmed")

    def _check_receipt(self,receipt):
        e,s=receipt["entity"],receipt["sequence"]
        self.resolver.view.assert_fresh()
        if (e,s) in self._blocked or self._partial.get((e,s))!=receipt or receipt["scope"]!=self.hierarchy or list(stamp(self.resolver.raw))!=receipt["raw_stamp"]:
            raise ValueError("partial_lexical_inference_blocked")
        i,view,p,_=self._states(s)
        if (i.revision_id,p.revision_id)!=(receipt["identity_revision"],receipt["property_revision"]) or not view.resolve(e)["uncertain"]:
            raise ValueError("partial_lexical_inference_blocked")

    def call(self,name,args):
        if name!="property_at":return super().call(name,args)
        e,s=self._coordinates(args);key=(e,s)
        if key in self._blocked:raise ValueError("partial_lexical_inference_blocked")
        receipt=self._partial.get(key)
        if receipt is None:return super().call(name,args)
        if args["property"]!=receipt["property"]:raise ValueError("partial_lexical_inference_blocked")
        old_handles=set(self.packets)
        try:
            self._check_receipt(receipt)
            out=super().call(name,args)
            self._check_receipt(receipt)
            d=out["data"]
            if d.get("status")!="unresolved" or d.get("reason")!="identity_uncertain" or d.get("value") is not None or d.get("witnesses"):
                raise ValueError("partial_lexical_inference_blocked")
            self.packets[out["handle"]]["lexical_binding"]=deepcopy(receipt)
            return {**out,"lexical_binding":deepcopy(receipt)}
        except (StaleRawView,HistoryLimit,NavigationLimit,KeyError,ValueError):
            for h in set(self.packets)-old_handles:self.packets.pop(h)
            self._blocked.add(key)
            self._partial.pop(key,None)
            raise ValueError("partial_lexical_inference_blocked")

    def finish(self,handles):
        packets=super().finish(handles)
        try:
            for packet in packets:
                receipt=packet.get("lexical_binding")
                if receipt is not None:
                    self._check_receipt(receipt)
                    d=packet["data"];a=packet["args"]
                    if (a["entity"],a["sequence"],a["property"])!=(receipt["entity"],receipt["sequence"],receipt["property"]) or d.get("status")!="unresolved" or d.get("reason")!="identity_uncertain" or d.get("value") is not None or d.get("witnesses"):
                        raise ValueError("partial_lexical_inference_blocked")
        except (StaleRawView,HistoryLimit,NavigationLimit,KeyError,ValueError):
            # Discard entire session on invalid final selection; no reused handles.
            self.packets.clear()
            self._blocked.update(self._partial)
            self._partial.clear()
            raise ValueError("partial_lexical_inference_blocked")
        return deepcopy(packets)

class SeparatedRouter(AdaptiveRouter):
    def _discover(self,tools,args,requested):
        d=tools.call("property_names_at",args)
        if d["status"]=="labels_only":return select_name(requested,d)
        if d["reason"]=="identity_uncertain" and isinstance(tools,SeparatedGoalTools):
            return tools.direct_label(args,requested)
        raise ValueError("canonical_vocabulary_unconfirmed")
