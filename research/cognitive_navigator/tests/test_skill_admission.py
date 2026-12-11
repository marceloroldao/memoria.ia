import os
import json
import subprocess
import sys
import pytest
from memoria_resolutiva.bdr_store import native_bdr_available
from research.cognitive_navigator.skill_admission import SkillAdmission
from research.cognitive_navigator.bench_induced_goals import sources

pytestmark=pytest.mark.skipif(not native_bdr_available(),reason="native BDR unavailable")
KEY=b"k"*32

@pytest.mark.parametrize("phase,expected",[("before_batch",0),("after_batch",1)])
def test_process_exit_publication(tmp_path,phase,expected):
    store=SkillAdmission(tmp_path/"skills",KEY)
    initial=store.initialize(sources(),host_approved=True)
    code="""import json,os,sys
from pathlib import Path
from research.cognitive_navigator.skill_admission import SkillAdmission
from research.cognitive_navigator.bench_skill_admission import ARCHIVE
from research.cognitive_navigator.live_online_goal_acquisition import fixture
root=Path(sys.argv[1])
entry=next(a['source'] for a in json.loads(ARCHIVE.read_bytes())['acquisition'] if a['kind']=='history')
db=SkillAdmission(root/'skills',b'k'*32)
with fixture(root/'validation',811,'frequencia',100) as val:
    checks=[(val[pol]['history'],val['tools']) for pol in ('positive','negative')]
    receipt,details=db.issue(entry,179,checks,host_approved=True)
    assert receipt
    def crash(p):
        if p==sys.argv[2]:os._exit(19)
    db.admit(entry,179,receipt,details,host_approved=True,hook=crash)
"""
    proc=subprocess.run([sys.executable,"-c",code,str(tmp_path),phase])
    assert proc.returncode==19
    state,sha,seq=SkillAdmission(tmp_path/"skills",KEY).active()
    assert state["generation"]==expected and len(state["library"]["programs"])==11+expected
    assert seq==initial["native_sequence"]+expected
    if expected==0:assert sha==initial["sha"]

def test_no_approval(tmp_path):
    db=SkillAdmission(tmp_path/"skills",KEY)
    with pytest.raises(ValueError,match="approval"):db.initialize(sources())
    with pytest.raises(ValueError,match="approval"):db.issue({},0,[])
    with pytest.raises(ValueError,match="approval"):db.admit({},0,{},[])
