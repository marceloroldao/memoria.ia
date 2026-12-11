from research.cognitive_navigator.pilot_m2 import cases, score, CASE_NAMES

def test_fixture_seed_and_oracle():
    rows=cases(123)
    assert rows==cases(123)
    assert [r["name"] for r in rows]==list(CASE_NAMES)
    assert rows!=cases(124)
    for c in rows:
        ids=[str(i) for i in range(len(c["facts"]))]
        if c["status"]=="answered":
            answer=c["expected"] if isinstance(c["expected"],str) else ", ".join(reversed(c["expected"]))
            result={"status":"citation_checked","answer":answer,"citations":[{"observation_id":ids[i]} for i in c["required"]]}
        else:
            result={"status":c["status"],"answer":"","citations":[]}
        assert score(c,ids,result,set(ids))["passed"]
        if c["required"]:
            result["citations"]=[]
            assert not score(c,ids,result,set())["passed"]

def test_collection_exact_set_not_partial():
    c=cases(7)[1]
    ids=[str(i) for i in range(len(c["facts"]))]
    result={"status":"citation_checked","answer":c["expected"][0],"citations":[{"observation_id":ids[i]} for i in c["required"]]}
    assert not score(c,ids,result,set(ids))["passed"]
