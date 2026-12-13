# M13.11P — Native delta prefix results

Verified [CI 49161096072](https://github.com/marceloroldao/memoria.ia/actions/runs/49161096072), native job 151229924541 and isolated structural gate 49161095962 passed. Head 805523341efa7af162a7e4c17469ff8305584c53. Same 16 fixtures as M13.10P, 208 matched checkpoints/reopens/duplicate checks, 192 exact final proof sets, 48 negative checks, zero provider calls.

| metric | full | delta |
|---|---:|---:|
| observation payload bytes |2601940|226380|
| all value bytes including head |2991404|674884|
| closed WAL bytes |3008508|702852|
| save ns |296833690|252913311|
| load ns |59250873|83429114|

WAL reduction 76.64%, value reduction 77.44%, observation payload reduction 91.30%. Rebuild rows unchanged at19968. Save/load times descriptive, fixed arm order, no process startup or full projection timing; delta load ~40.8% higher. This is WAL file size not total database footprint; no net latency guarantee. Trusted single writer, immutable observation chunks and exact cursor reconstruction. Stable core and BDR unchanged.

Next M13.12P: verify atomic three-record checkpoint recovery after process termination before commit and after durable ACK, and deliberate truncation of copied WAL transactions. Require exact previous/current snapshot and cursor parity, absence of partially committed chunk/cursor keys, idempotent retry, independent final proof parity. No physical power-loss or concurrent writer claim.
