from research.cognitive_navigator.property_witnesses import matches_assertion

def test_exact_controlled_role_and_source_binding():
    row={"entity":"alpha","property":"codigo","value":"azul","lineage":"a","evidence_id":"id"}
    w={"status":"observed","source_id":"a","observation_id":"id","source_text":"O codigo de Alpha é Azul."}
    assert matches_assertion(row,w)
    for text in ("O codigo de Azul é Alpha.","O codigo de Alpha é Azul?","O codigo de Alpha não é Azul.","O peso de Alpha é Azul."):
        assert not matches_assertion(row,{**w,"source_text":text})
    assert not matches_assertion(row,{**w,"source_id":"foreign"})
    assert not matches_assertion(row,{**w,"observation_id":"other"})
