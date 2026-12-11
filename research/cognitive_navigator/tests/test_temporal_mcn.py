import json
import os
import pytest
from research.cognitive_navigator.temporal_m2 import open_fixture, SCOPE, evaluate, run_case
from research.cognitive_navigator.m1 import TextNavigator, Dispatcher
from research.cognitive_navigator.agent import ModelReply, run_agent
from memoria_resolutiva.bdr_store import native_bdr_available

@pytest.mark.parametrize("backend",["sqlite","bdr"])
def test_r7_real_core_cold_reopen_scope_and_operations(tmp_path,backend):
    if backend=="bdr" and not native_bdr_available():
        if os.getenv("MCN_REQUIRE_BDR")=="1":
            pytest.fail("required native BDR unavailable")
        pytest.skip("native BDR unavailable")
    f,raw,runtime,journal,addr,revisions,obs,foreign=open_fixture(tmp_path,7,backend)
    before=journal.index_path.read_bytes()
    nav=TextNavigator(runtime.index,hierarchy_id=SCOPE,observations=raw.ordered_from(0),state_reader=journal)
    gate=Dispatcher(nav)
    found=gate.call("locate_text",{"fragment":f["name"]})["data"]
    assert int(found["query_addresses"][0])==addr
    assert len(found["matches"])==3
    for op,i in [("current",2),("previous",1),("change",2)]:
        c=gate.call("temporal",{"address":str(addr),"operation":op})["data"]["context"]
        assert c["status"]=="resolved" and c["revision_id"]==revisions[i].revision_id
    c=gate.call("temporal",{"address":str(addr),"operation":"change"})["data"]["context"]
    assert list(map(int,c["removed_addresses"]))==list(revisions[1].payload_addresses)
    assert list(map(int,c["added_addresses"]))==list(revisions[2].payload_addresses)
    for op,anchor,i in [("reverse",revisions[2],1),("forward",revisions[0],1)]:
        c=gate.call("temporal",{"address":str(addr),"operation":op,"anchor_revision_id":anchor.revision_id})["data"]["context"]
        assert c["revision_id"]==revisions[i].revision_id
    assert gate.call("temporal",{"address":str(addr),"operation":"reverse","anchor_revision_id":foreign.revision_id})["status"]=="rejected"
    assert gate.call("witnesses",{"trajectory_id":foreign.trajectory_ids[0]})["status"]=="rejected"
    assert gate.call("temporal",{"address":"0","operation":"current"})["data"]["context"]["status"]=="unresolved"
    assert journal.index_path.read_bytes()==before

class Script:
    def __init__(self): self.states=[]
    def complete(self,instructions,prompt):
        state=json.loads(prompt);self.states.append(state)
        if state.get("phase")=="final_only":
            assert state["temporal_packets"][0]["context"]["operation"]=="current"
            action={"final":{"status":"unresolved","answer":"","citations":[]}}
        else:
            action={"calls":[{"name":"temporal","args":{"address":"42","operation":"current"}}]}
        return ModelReply(json.dumps(action),10,10)

class Gate:
    def call(self,name,args):
        return {"status":"ok","data":{"context":{"operation":"current","status":"resolved"},"result":{"temporal":{"revisions":[]}}}}

def test_finalization_retains_temporal_packet():
    model=Script()
    result=run_agent(model,Gate(),"estado?",max_rounds=1,guided=True,reserve_final=True,temporal_mode=True)
    assert result["status"]=="unresolved"
    assert result["metrics"]["finalization_calls"]==1
    assert result["metrics"]["no_progress_rounds"]==0

def test_fixture_oracle_requires_actual_r7_call(tmp_path):
    f,raw,runtime,journal,addr,revs,obs,foreign=open_fixture(tmp_path,123,"sqlite")
    result={"status":"citation_checked","answer":f["values"][2],"citations":[{"observation_id":obs[2]}]}
    assert not evaluate(f,"current",addr,revs,obs,result,[])["passed"]
    nav=TextNavigator(runtime.index,hierarchy_id=SCOPE,observations=raw.ordered_from(0),state_reader=journal)
    data=Dispatcher(nav).call("temporal",{"address":str(addr),"operation":"current"})
    assert evaluate(f,"current",addr,revs,obs,result,[data])["passed"]
