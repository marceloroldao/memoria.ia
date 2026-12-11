import pytest
from research.cognitive_navigator.epistemic_guard import surface_kind,recover_bindings

@pytest.mark.parametrize("text,kind",[
 ("O código do motor A é B.","declarative_surface"),
 ("O código do motor A é B?","interrogative_marker"),
 ('"O código do motor A é B."',"unclassified_surface"),
 ("O código do motor A é B","unclassified_surface"),
 ("O código do motor A é B. Talvez.","unclassified_surface"),
])
def test_surface_kind(text,kind):assert surface_kind(text)==kind

def test_recover_exact_roles():
    f={"alternatives":[[["meu","gato","é","$0"]],[["a","cor","do","gato","$0","é","$1"]]]}
    c=[{"quote":"Meu gato é Nex."},{"quote":"A cor do gato Nex é Azul."}]
    assert recover_bindings(f,c)=={"$0":"nex","$1":"azul"}
    c[1]["quote"]="A cor do gato Outro é Azul."
    assert recover_bindings(f,c) is None
