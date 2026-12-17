"""Synthetic cross-process R7 and native BDR checks."""
from pathlib import Path
import sys
from .mcn_object_history import ObjectHistory, resolve_object, summarize, clock


def expect_error(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("invalid operation accepted")


def test():
    class View:
        def resolve(self,label):
            return dict(aliases=["caralpha"],uncertain=[])
    rows = [dict(label=label,terminal="caralpha") for label in ("caralpha","kombi")]
    assert resolve_object(rows,View(),"kombi")=="caralpha"
    assert resolve_object(rows,View(),"verde") is None
    assert resolve_object(rows+[dict(label="kombi",terminal="carbeta")],View(),"kombi") is None
    assert summarize([])["current"] is None
    for values in (["verde","preto"],["verde","preto","preto"],["verde","azul","verde"]):
        out = summarize([dict(value=v) for v in values])
        assert out["current"]["value"]==values[-1]
        assert out["previous"]["value"]==("azul" if values[-1]=="verde" else "verde")
    for bad in (-1,True,1.5):
        expect_error(lambda:clock(bad))
    print("PASS: scope-independent logic, ambiguous alias and prior distinct value")


def seed(root):
    from .bench_identity_r6 import pair
    db = ObjectHistory(root)
    def vehicle(uid,alias,scope):
        return pair(uid,alias,context=uid,hierarchy=scope,terminal=uid,prefix=uid)
    a = vehicle("caralpha","kombi","garage")
    b = vehicle("carbeta","van","garage")
    db.registry.publish("garage",1,a+b)
    db.registry.publish("other",1,vehicle("caralpha","kombi","other"))
    db.registry.publish("garage",50,[r for r in a if r["label"]=="caralpha"]+b)
    event = ("garage","caralpha","color","verde",10,"receipt1")
    assert db.admit(*event)
    assert not db.admit(*event)
    db.admit("garage","carbeta","color","verde",10,"receipt2")
    db.admit("other","caralpha","color","azul",10,"receipt3")
    db.admit("garage","caralpha","owner","Ana",12,"receipt4")
    db.admit("garage","caralpha","color","preto",20,"paint1")
    db.admit("garage","caralpha","color","preto",30,"inspection1")
    for label,seq,src in [("caralpha",20,"collision"),("caralpha",15,"past"),
                          ("caralpha",40,"paint1"),("kombi",40,"alias"),("verde",40,"similar")]:
        expect_error(lambda:db.admit("garage",label,"color","azul",seq,src))
    print("PASS: native admission, idempotence, replay conflict, alias write and backdating")


def reopen(root):
    from memoria_resolutiva.bdr_store import native_bdr_available
    assert native_bdr_available()
    db = ObjectHistory(root)
    def query(label,at):
        return db.read("garage",label,"color",at)
    assert query("kombi",0)["status"]=="unresolved"
    assert query("kombi",5)["status"]=="unknown_property"
    assert query("kombi",19)["current"]["value"]=="verde"
    after = query("kombi",30)
    assert after["object"]=="caralpha" and after["changes"]==1
    assert after["current"]["value"]=="preto" and after["previous"]["value"]=="verde"
    assert [r["source"] for r in after["history"]]==["receipt1","paint1","inspection1"]
    assert query("van",30)["current"]["value"]=="verde"
    assert db.read("other","kombi","color",30)["current"]["value"]=="azul"
    assert db.read("garage","kombi","owner",30)["current"]["value"]=="Ana"
    assert query("kombi",50)["status"]=="unresolved"
    assert query("caralpha",50)==after
    assert query("preto",50)["status"]=="unresolved"
    print("PASS: cold reopen, earlier and current state, scope, property, vehicle isolation, revoked alias")


if __name__=="__main__":
    if len(sys.argv)==1:
        test()
    else:
        {"seed":seed,"reopen":reopen}[sys.argv[1]](Path(sys.argv[2]))
