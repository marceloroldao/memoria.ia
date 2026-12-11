import pytest
from research.cognitive_navigator.connector_shadow import induce
def p(name,pattern,seq="$current"):
    return {"name":name,"pattern":pattern,"steps":[{"op":"property_at","args":{"entity":"$entity","property":"$property","sequence":seq}}],"final":[0]}
def test_single_aligned_pair_and_plan_scope():
    a=p("a","veja {property} de {entity}.")
    b=p("b","veja {property} para {entity}.")
    c=p("c","consulte {property} de {entity}.")
    d=p("d","busque {property} de {entity} antes.","$previous")
    out=induce([a,b,c,d])
    assert len(out["relations"])==1
    assert [v["pattern"] for v in out["candidates"]]==["consulte {property} para {entity}."]
def test_no_pair_when_prefix_or_temporal_role_changes():
    a=p("a","veja {property} de {entity}.")
    b=p("b","consulte {property} para {entity}.")
    c=p("c","veja {property} para {entity}.","$previous")
    assert not induce([a,b,c])["relations"]
def test_conflicting_existing_target_blocks():
    a=p("a","veja {property} de {entity}.")
    b=p("b","veja {property} para {entity}.")
    c=p("c","consulte {property} de {entity}.")
    d=p("d","consulte {property} para {entity}.","$previous")
    out=induce([a,b,c,d])
    assert d["pattern"] in out["conflicts"] and not out["candidates"]
def test_no_transitive_chaining():
    a=p("a","veja {property} de {entity}.")
    b=p("b","veja {property} para {entity}.")
    c=p("c","busque {property} para {entity}.")
    d=p("d","busque {property} com {entity}.")
    e=p("e","consulte {property} de {entity}.")
    out=induce([a,b,c,d,e])
    assert "consulte {property} com {entity}." not in [x["pattern"] for x in out["candidates"]]
