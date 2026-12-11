import copy
import pytest
from research.cognitive_navigator.paraphrase_families import expand,compile_families,FamilyShadow
from research.cognitive_navigator.bench_paraphrase_families import all_sources

def p(name,pattern,seq):
    return {"name":name,"pattern":pattern,"steps":[{"op":"property_at","args":{"entity":"$entity","property":"$property","sequence":seq}}],"final":[0]}
def test_recombine_only_matching_plan():
    a=p("a","veja {property} de {entity} agora.","$current")
    b=p("b","consulte {property} de {entity} no presente.","$current")
    c=p("c","busque {property} de {entity} na revisão anterior.","$previous")
    out=expand([a,b,c])
    assert {x["pattern"] for x in out["candidates"]}=={"veja {property} de {entity} no presente.","consulte {property} de {entity} agora."}
def test_conflicting_temporal_roles_quarantined():
    a=p("a","veja {property} de {entity} agora.","$current")
    b=p("b","consulte {property} de {entity} no presente.","$current")
    c=p("c",a["pattern"],"$previous")
    out=expand([a,b,c]);assert a["pattern"] in out["conflicts"] and not out["candidates"]
def test_generated_conflict_quarantined():
    a=p("a","veja {property} de {entity} agora.","$current")
    b=p("b","consulte {property} de {entity} no presente.","$current")
    c=p("c","veja {property} de {entity} antes.","$previous")
    d=p("d","busque {property} de {entity} no presente.","$previous")
    out=expand([a,b,c,d]);assert "veja {property} de {entity} no presente." in out["conflicts"]
    assert all(x["pattern"] not in out["conflicts"] for x in out["candidates"])
def test_existing_conflict_cannot_be_generated():
    a=p("a","veja {property} de {entity} agora.","$current")
    b=p("b","consulte {property} de {entity} no presente.","$current")
    target="veja {property} de {entity} no presente."
    out=expand([a,b],blocked=[target])
    assert target in out["conflicts"] and all(x["pattern"]!=target for x in out["candidates"])
def test_provenance_and_approval():
    src=all_sources();base,lib=compile_families(src,host_approved=True)
    assert len(base["programs"])==14 and len(lib["candidates"])==8
    with pytest.raises(ValueError,match="approval"):FamilyShadow(src,lib)
    altered=copy.deepcopy(lib);altered["candidates"][0]["parents"]=[]
    with pytest.raises(ValueError,match="provenance"):FamilyShadow(src,altered,host_approved=True)
