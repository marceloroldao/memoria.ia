"""Independent finite check of accepted action sequences through length six."""
from datetime import date, timedelta
from itertools import product
from .episode_clock import Event, replay


def test():
    base = date(2024,1,1)
    key = ("scope","user","activity","episode")
    labels = dict(S="start", F="finish", C="continue", P="pause", R="resume")
    valid = total = 0
    for n in range(1,7):
        for seq in product(labels,repeat=n):
            rows = [Event(str(i),*key,labels[k],base+timedelta(i),base+timedelta(i))
                    for i,k in enumerate(seq)]
            # An episode must be S followed by zero or more C or PR groups, then F.
            inner = "".join(seq[1:-1])
            expected = seq[0]=="S" and seq[-1]=="F" and inner.replace("PR","").strip("C")==""
            out = replay(rows,key,rows[-1].reported,complete=True)
            assert (out["status"]=="proposal")==expected, (seq,expected,out)
            valid += int(expected)
            total += 1
    assert (total,valid)==(19530,12)
    print(total,"sequences checked,",valid,"accepted")


if __name__=="__main__":
    test()
