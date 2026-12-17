"""Post-freeze transfer check. These cases are never used by the learner."""
from . import mcn_reference_growth as growth
from . import mcn_reference_memory as v1

CASES = (
    ("outdoor cameras","These cameras are waterproof."),
    ("plastic gears","These gears are worn."),
    ("copper wires","These wires are insulated."),
    ("ceramic tiles","My tiles are broken."),
    ("plastic folders","My folders are yellow."),
    ("indoor plants","My plants are healthy."),
    ("relés térmicos","Esses relés são confiáveis."),
    ("painéis solares","Esses painéis são eficientes."),
    ("ventiladores industriais","Esses ventiladores são grandes."),
    ("móveis antigos","Aqueles móveis são pesados."),
    ("discos rígidos","Aqueles discos são lentos."),
    ("rolamentos metálicos","Aqueles rolamentos são pequenos."),
    ("baterias externas","Minhas baterias são recarregáveis."),
    ("antenas direcionais","Minhas antenas são leves."),
    ("bicicletas elétricas","Minhas bicicletas são rápidas."),
)
UNKNOWN = (
    ("protective helmets","Our helmets are white."),
    ("plastic cups","These cups look nice."),
    ("ferramentas manuais","Essas ferramentas são úteis."),
    ("copos térmicos","Meus copos são novos."),
    ("blue towels","This towel is clean."),
)


def check():
    train_words = {w for name,_,_ in growth.EPISODES for w in v1.words(name)}
    assert all(v1.words(short)[1] not in train_words for _,short in CASES)
    assert v1.restore()["rules"]==growth.materialize(growth.start())["rules"]
    policies = {"v1":v1.restore(),"v2":growth.restore()}
    for group,cases in (("known",CASES),("unknown",UNKNOWN)):
        scores = {}
        for version,policy in policies.items():
            correct = 0
            for name,short in cases:
                rows = [(0,2,"user",short),(0,1,"user",name+".")]
                proposals = [x for x in v1.trace(policy,[name],rows) if x["status"]=="proposed"]
                assert all(x["choices"]==[name] for x in proposals)
                correct += bool(proposals)
            scores[version]=correct
        print(group,len(cases),scores)
        assert scores==dict(v1=0,v2=15 if group=="known" else 0)
    for name,short in CASES:
        body = v1.words(short)[1]
        other = body+" extra" if name.startswith(body+" ") else "extra "+body
        rows = [(0,1,"user",name+"."),(0,2,"user",short)]
        assert v1.trace(policies["v2"],[name,other],rows)[0]["status"]=="ambiguous"
        assert v1.trace(policies["v2"],[name],[rows[0],(1,2,"user",short)])[0]["status"]=="no_prior_name"
        assert v1.trace(policies["v2"],[name],[(0,1,"assistant",name+"."),rows[1]])[0]["status"]=="no_prior_name"
    print("PASS: 45 competing, cross-session and assistant controls")


if __name__=="__main__":
    check()
