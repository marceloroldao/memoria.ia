"""Opt-in structural refinement and conservative evidence-path gate.

Host-supplied query decomposition, not learned semantic understanding.
No admission, external calls, or changes to core occurrence ranking.
"""
from dataclasses import asdict
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_text_recall import structural_text_symbol
from memoria_resolutiva.textual import tokenize
from .indexed_locator import IndexedTextNavigator
from .m1 import Dispatcher,TOOLS

PATH_TOOLS={**TOOLS,"refine_text":(("fragment",),())}
PATH_GUIDANCE="""
Additional tool refine_text({"fragment":"two or more distinctive exact words"})
returns ONLY occurrences containing every normalized word, not a semantic search.
Use it to disambiguate broad searches, including ownership words. Read witnesses.
The trusted contract lists ordered evidence stages. For an answered final, cite
exact quotes in stage order, one distinct observation per stage. Every stage
must contain its listed terms; neighboring stage quotes must share an exact
rare token outside the question and stage terms. The answer must occur in the
last quote. If a link or terminal value is missing, continue investigating or
abstain. This is a structural check, not a guarantee of semantic truth.
"""

class RefinedNavigator(IndexedTextNavigator):
    def refine_text(self,fragment):
        self._charge("refine_text")
        if not isinstance(fragment,str) or not 0<len(fragment.encode("utf-8"))<=1024:
            raise ValueError("invalid fragment")
        addresses=self._addresses([structural_text_symbol(t) for t in tokenize(fragment)])
        terms=tuple(dict.fromkeys(addresses))
        lists=[self._postings.postings.get(a,()) for a in terms]
        # Select from the smallest posting; check actual occurrence membership.
        candidates=[]
        for tid in min(lists,key=len):
            row=self._rows[tid]
            if all(a in row.addresses for a in terms):
                candidates.append(row)
                if len(candidates)>self._max_rows:
                    return {"status":"bounded","matches":[],"query_addresses":list(addresses)}
        if not candidates:
            return {"status":"unresolved","matches":[],"query_addresses":list(addresses)}
        subset=StructuralTrajectoryIndex.restore(sorted(candidates,key=lambda r:r.trajectory_id))
        matches=subset.resolve_addresses(addresses,hierarchy_id=self._hierarchy,limit=self._max_rows+1)
        return {"status":"candidates","matches":[asdict(m) for m in matches],"query_addresses":list(addresses)}

class PathDispatcher(Dispatcher):
    tool_specs=PATH_TOOLS

class EvidenceContract:
    """Trusted experiment host defines stages, not answer values.

    Requires exactly one distinct cited witness per ordered stage, exact text
    containment, stage words, a shared rare non-query token at each boundary,
    and terminal answer token sequence. Not semantic entailment or completeness
    for arbitrary language. In particular a wrong role/value in a fully linked
    chain can still pass. Scope counts come only from authorized trajectories.
    """
    def __init__(self,nav,question,stages,*,max_bridge_occurrences=8):
        if not 2<=len(stages)<=6 or not 2<=max_bridge_occurrences<=32:
            raise ValueError("invalid evidence contract")
        self.nav=nav
        self.stages=tuple(tuple(dict.fromkeys(tokenize(s))) for s in stages)
        if any(not s or len(s)>8 for s in self.stages): raise ValueError("invalid stage")
        self.excluded=set(tokenize(question)).union(*map(set,self.stages))
        self.max_bridge_occurrences=max_bridge_occurrences
    def describe(self):
        return {"stages":[list(s) for s in self.stages],"max_bridge_occurrences":self.max_bridge_occurrences,
                "requires_distinct_ordered_witnesses":True,"semantic_entailment":False}
    def verify(self,answer,citations,delivered):
        def reject(reason): return {"passed":False,"reason":reason}
        if len(citations)!=len(self.stages): return reject("missing_or_extra_stage")
        ids=[c["observation_id"] for c in citations]
        if len(set(ids))!=len(ids): return reject("reused_occurrence")
        words=[]
        for c,stage in zip(citations,self.stages):
            q=c["quote"]
            if not q or q not in delivered.get(c["observation_id"],""): return reject("quote_not_delivered")
            tokens=tuple(tokenize(q))
            if not set(stage)<=set(tokens): return reject("stage_terms_missing")
            words.append(tokens)
        bridges=[]
        for left,right in zip(words,words[1:]):
            common=set(left)&set(right)-self.excluded
            rare=sorted(t for t in common if 2<=len(self.nav._postings.postings.get(structural_text_symbol(t),()))<=self.max_bridge_occurrences)
            if not rare: return reject("missing_rare_bridge")
            bridges.append(rare)
        a=tuple(tokenize(answer));last=words[-1]
        if not a or not any(last[i:i+len(a)]==a for i in range(len(last)-len(a)+1)):
            return reject("terminal_answer_not_witnessed")
        return {"passed":True,"reason":"structural_path_checked_not_semantic","bridges":bridges}
