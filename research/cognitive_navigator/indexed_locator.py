"""Optional experimental address postings. Immutable authorized snapshot, no core changes."""
from dataclasses import asdict
from types import MappingProxyType
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from .m1 import TextNavigator

class AddressPostings:
    """Exact union of occurrences sharing any query address.

    No semantic ranking, cross-occurrence stitching, writes, or global hierarchy lookup.
    For an over-limit union, early exit is equivalent to Navigator.locate's bounded
    response: positive-overlap candidates beyond the limit are never silently truncated.
    """
    def __init__(self, rows, hierarchy_id):
        scoped = {t.trajectory_id:t for t in rows if t.hierarchy_id==hierarchy_id}
        postings={}
        for tid,row in scoped.items():
            for address in set(row.addresses):
                postings.setdefault(address,[]).append(tid)
        self.hierarchy_id=hierarchy_id
        self.rows=MappingProxyType(scoped)
        self.postings=MappingProxyType({a:tuple(ids) for a,ids in postings.items()})

    def locate(self, addresses, *, max_rows=64):
        if not addresses or any(type(a) is not int or a<0 for a in addresses) or not 1<=max_rows<=256:
            raise ValueError("invalid query or limit")
        selected=set()
        for address in dict.fromkeys(addresses):
            for tid in self.postings.get(address,()):
                selected.add(tid)
                if len(selected)>max_rows:
                    return {"status":"bounded","matches":[]}
        if not selected:
            return {"status":"unresolved","matches":[]}
        # Preserve actual core ranking rather than reimplement its geometry/ties.
        subset=StructuralTrajectoryIndex.restore(self.rows[tid] for tid in sorted(selected))
        matches=subset.resolve_addresses(addresses,hierarchy_id=self.hierarchy_id,limit=max_rows+1)
        return {"status":"candidates","matches":[asdict(m) for m in matches]}

class IndexedTextNavigator(TextNavigator):
    """Opt-in research variant; construction remains O(N), other tools unchanged."""
    def __init__(self,index,*,hierarchy_id,**kwargs):
        super().__init__(index,hierarchy_id=hierarchy_id,**kwargs)
        self._postings=AddressPostings(self._rows.values(),hierarchy_id)

    def locate(self,addresses):
        self._charge("locate")
        return self._postings.locate(self._addresses(addresses),max_rows=self._max_rows)
