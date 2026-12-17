"""Collect blind identity review packets for V3, without writing any links."""
from hashlib import sha256
from .mcn_reference_memory import words


def inspect_frames(rows,frames):
    sources = {}
    prior = {}
    copies = {}
    for session,j,role,text in sorted(rows):
        if role!="user":
            continue
        if j in sources:
            raise ValueError("duplicate source handle")
        signature = (session,sha256(text.encode()).hexdigest())
        copies[j] = prior.setdefault(signature,j)
        sources[j] = (session,text)

    def read(span,session):
        j,a,b = span
        if j not in sources or sources[j][0]!=session:
            raise ValueError("outside selected user session")
        body = sources[j][1]
        if not 0<=a<b<=len(body):
            raise ValueError("invalid bounds")
        return dict(span=span,first_copy=copies[j],phrase=body[a:b],
                    before=body[max(0,a-64):a],after=body[b:b+64])

    result = []
    for frame in frames:
        if not frame["earlier_spans"]:
            continue
        session = frame["session"]
        mention = read(frame["mention"],session)
        target = words(mention["phrase"])
        if len(target)!=3 or target[0]!=frame["marker"]:
            raise ValueError("bad mention")
        j,a,_ = mention["span"]
        anchors = []
        for span in frame["earlier_spans"]:
            candidate = read(span,session)
            k,_,end = span
            name = words(candidate["phrase"])
            if len(name)!=3 or name[1:]!=target[1:] or (k,end)>(j,a):
                raise ValueError("mismatched or future anchor")
            anchors.append(candidate)
        result.append(dict(session=session,mention=mention,anchors=anchors,
                           repeated_message=copies[j]!=j,identity="unverified"))
    return result


def test():
    from .mcn_reference_composition import coverage,restore
    rows = [(1,3,"user","Copper wire clips."),(1,4,"user","My wire clips are blue."),
            (1,5,"user","My wire clips are blue.")]
    frames = coverage(restore(),rows)
    checks = inspect_frames(rows,frames)
    assert len(checks)==2 and checks[1]["repeated_message"] and not checks[0]["repeated_message"]
    for first in [(2,3,"user",rows[0][3]),(1,3,"assistant",rows[0][3]),(1,3,"user","Other blue clips.")]:
        try:
            inspect_frames([first]+rows[1:],frames)
        except ValueError:
            continue
        raise AssertionError("invalid source accepted")
    print("PASS session, speaker, repeated payload and phrase checks")


if __name__=="__main__":
    test()
