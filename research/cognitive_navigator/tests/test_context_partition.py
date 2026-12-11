from research.cognitive_navigator.context_partition import hypotheses,consensus,condition,information
def row(a,b):return {"inputs":a,"output":b}
def test_context_not_global():
    rows=[row([3,1,2],[1,2,3]),row([5,4,3,2,1],[5,4,3,2,1]),row([1,3,5,2,4],[5,4,3,2,1]),row([4,2,3,1],[1,2,3,4])]
    h=hypotheses(rows);assert h
    assert consensus(h,[2,4,1,5,3])==[5,4,3,2,1]
def test_contradiction():
    assert not hypotheses([row([1,2,3],[1,2,3]),row([1,2,3],[3,2,1])])
def test_condition_features():
    assert condition(("n5","first_gt_last"),[5,1,3,2,4])
    assert not condition(("n5","first_gt_last"),[4,1,3,2,5])
