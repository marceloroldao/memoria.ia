import json
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from .arity_certificate import DomainGate
from .bench_compositional_synthesis import fixture,teacher,definitions,packets
from .live_goal_protocol_ablation import score
from .induced_goal_procedures import encode,digest
from memoria_resolutiva.bdr_store import native_bdr_available
def main():
    assert native_bdr_available()
    source=json.loads((Path(__file__).parent/"results/M3_COMPOSITIONAL_SYNTHESIS_48788415567.json").read_text())
    rows=source["acquisition"]["observations"];lib=source["libraries"]["synthesized"]
    g=DomainGate(lib,rows,host_approved=True);archive={};cases=[];validation=[]
    with TemporaryDirectory() as tmp,ExitStack() as stack:
        root=Path(tmp)
        train=stack.enter_context(fixture(root/"validation",6101,"vazao",1000,5))
        holds=[stack.enter_context(fixture(root/"hold1",5303,"pressao",1000,5)),stack.enter_context(fixture(root/"hold2",5507,"rotacao",10000,5))]
        defs=[definitions(f) for f in holds]
        assert digest(encode(defs))==source["definitions_sha"]
        a=train["allowed"][::-1]
        for l in ("alpha","beta","gamma","delta","control","shift","zeta"):
            validation.append({"label":l,"result":g.validate(l,a,train["allowed"],lambda l,x:teacher(train,l,x,archive))})
        for f,ds in zip(holds,defs):
            for c in ds:
                y,reason=g.predict(c["label"],c["inputs"],f["allowed"])
                actual=packets(f,y) if y else []
                ok=score(actual,[f["expected"](s) for s in c["expected"]]) if c["expected"] else not actual
                cases.append({"case":c,"delivery":y,"reason":reason,"correct":ok,"wrong_nonempty":bool(actual) and not ok})
    assert not any(c["wrong_nonempty"] for c in cases)
    assert sum(c["correct"] for c in cases if c["case"]["group"]=="positive")==24
    assert any(v["label"]=="shift" and v["result"]["status"]=="conflict" for v in validation)
    result={"cases":cases,"validation":validation,"teacher_archive":archive,"provider_calls":0}
    p=Path("benchmark-results/mcn-arity-certificate.json");p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(result,indent=2))
    print("MCN_ARITY_CERTIFICATE_RESULT "+json.dumps(result,separators=(",",":")))
if __name__=="__main__":main()
