"""Out-of-pattern probes for the frozen reference snapshot, no fitting."""
from .mcn_reference_memory import aliases, resolve, restore, trace

# Deliberately new markers, different modifier position and grammatical number.
NOVEL = (
    ("titanium rings", "these rings"), ("wire clips", "my clips"),
    ("travel guides", "those guides"), ("solar panels", "the panels"),
    ("papéis coloridos", "esses papéis"), ("paredes verdes", "as paredes"),
    ("pinos dourados", "aqueles pinos"), ("fitas largas", "minhas fitas"),
    ("battery packs", "the pack"), ("sapatos pretos", "o sapato"),
    ("fast charging cable", "the charging cable"), ("bancos altos", "os bancos"),
)
# Same last word points to two items. Only a longer reference is informative.
CONFLICTS = (
    ("small silk scarves","large linen scarves","the scarves","the silk scarves"),
    ("blue bicycle lights","white desk lights","the lights","the bicycle lights"),
    ("old coffee filters","new water filters","the filters","the water filters"),
    ("small wool hats","winter ski hats","the hats","the ski hats"),
)


def probe():
    state = restore()
    labels = [a for a,b in NOVEL]
    index = aliases(state,labels)
    counts = {"correct":0,"unresolved":0,"wrong":0}
    for full,short in NOVEL:
        got = resolve(index,short)
        counts["correct" if got==full else "unresolved" if got is None else "wrong"]+=1
    assert counts==dict(correct=5,unresolved=7,wrong=0)
    for i,(a,b,short,longer) in enumerate(CONFLICTS):
        labels = [a,b]
        rows = [(0,1,"user",a+"."),(0,2,"user",b+".")]
        for order in (labels,labels[::-1]):
            ambiguous = trace(state,order,rows+[(0,3,"user",short+".")])
            assert len(ambiguous)==1 and ambiguous[0]["status"]=="ambiguous"
            precise = trace(state,order,rows+[(0,3,"user",longer+".")])
            assert len(precise)==1 and precise[0]["status"]=="proposed"
            assert precise[0]["choices"]==[a if i<2 else b]
    print("Mixed transfer",counts,"ambiguous 4/4 blocked, specific 4/4 linked")


if __name__=="__main__":
    probe()
