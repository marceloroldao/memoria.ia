import random
from research.cognitive_navigator.indexed_locator import AddressPostings,IndexedTextNavigator
from research.cognitive_navigator.navigator import Navigator
from research.cognitive_navigator.bench_postings import corpus,reference,SCOPE
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_text_recall import structural_text_symbol

def test_exact_parity_on_random_queries():
    rng=random.Random(20261211)
    index=StructuralTrajectoryIndex()
    for i in range(180):
        index.ingest_addresses([rng.randrange(20) for _ in range(rng.randrange(1,9))],
            hierarchy_id=SCOPE if i%7 else "other",source_id="source",sequence=i,observation_id=str(i))
    before=index.snapshot()
    p=AddressPostings(before,SCOPE)
    for _ in range(200):
        q=[rng.randrange(25) for _ in range(rng.randrange(1,9))]
        for cap in (1,8,64,256):
            assert p.locate(q,max_rows=cap)==reference(index,q,max_rows=cap)
    assert index.snapshot()==before

def test_limits_and_scope():
    index=corpus(100)
    p=AddressPostings(index.snapshot(),SCOPE)
    assert p.locate([1])=={"status":"bounded","matches":[]}
    assert p.locate([999999])=={"status":"unresolved","matches":[]}
    assert len(p.locate([100050])["matches"])==1
    assert p.locate([100050,100050])==reference(index,[100050,100050])

def test_opt_in_navigator_contract():
    index=StructuralTrajectoryIndex()
    address=structural_text_symbol("antena")
    index.ingest_addresses([address,12,13],hierarchy_id=SCOPE,source_id="source",sequence=0,observation_id="obs")
    nav=IndexedTextNavigator(index,hierarchy_id=SCOPE)
    ref=Navigator(index,hierarchy_id=SCOPE)
    response=nav.locate_text("antena")
    assert response["matches"]==ref.locate([address])["matches"]
    tid=response["matches"][0]["trajectory_id"]
    assert nav.inspect(tid)==ref.inspect(tid)
    assert nav.follow()==ref.follow()
