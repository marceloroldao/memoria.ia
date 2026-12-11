# Memoria.ia v2.0.0-rc4 — Structured evidence verification

Package `2.0.0rc4`. Base commit `e50ac89acdf45cf6b21db2135180e46aedd6b3d1`
(`v2.0.0-rc3`). Native dependency [BDR v1.2.0-rc4](https://doi.org/10.5281/zenodo.22948288)
at `317882a00f041fc1568ff986af8016b09453f21a`.

**Status: under validation.** The natural-language pilot has open release gates.

## Verified evidence

`POST /api/v1/evidence/verified` accepts an exact structured request with
`subject`, `predicate`, `object`, and optional `polarity`, `namespace`, and
`epoch`. A source stored through `/api/v1/evidence/relations` can support a
request under `structured-assertion-v1` when its `source_text` is a JSON object
containing exactly `subject`, `predicate`, `object`, and `polarity`. Polarity is
either `positive` or `negative`, and defaults to `positive` on the request.

The verifier compares the assertion with both the stored edge and the request.
It returns a `VerifiedEvidence` list with one minimal source passage or `[]`
when it finds no valid support, including cases with conflicting polarities.
The passage records origin, evidence ID, byte offsets and SHA-256 over the
stored UTF-8 source. The verifier replays the same rule after cold reopen.
The rule confirms what the preserved source asserts. Source trust remains a
separate property.

`POST /api/v1/evidence/verified-calculation` takes the `subject` of a stored
calculation plan with optional `namespace` and `epoch`. The plan is a verified
`calculation_plan` assertion whose object is a JSON string with `operation`,
`operands`, and `unit`. The operands are distinct subjects with verified
`quantity` assertions. For example, an operand object can be `11.25 USD`. A
plan can specify a sum of two to 32 operands or the ordered difference of two
operands. The result cites the plan and each quantity. Missing support,
ambiguity, conflicting polarity, and mismatched units yield `[]`. The proof
applies to the declared expression. Whether that expression represents a
natural-language question or a complete real-world set requires independent
support.

`POST /api/v1/evidence/infer` continues to expose structural paths and their
raw provenance. Those paths carry `evidence_verified: false`. Existing episode
persistence accepts historical data. The RC3 experimental BDR mirror remains
documented in the [RC3 notes](RELEASE_NOTES_v2.0.0-rc3.md).

## Natural-language pilot

This path is experimental. Its updated `have` guard and F21 are matcher
regressions. F21 checks preservation of a paraphrase match with a content
term. Its single visit does not establish frequency.

| Gate | Criteria retained | Frozen Phase A |
| --- | --- | --- |
| G1 | Raw leakage ≤ 10% | 0/85 emitted |
| G2 | LME ≥ 44/47 and LoCoMo ≥ 211/275 | 4/47 LME and 1/273 in the original LoCoMo scorer; 1/275 on the fixed pilot denominator |
| G3 | Evidence precision ≥ 50% LME and ≥ 30% LoCoMo | 4/6 and 1/6 |
| G4 | Mean context ≤ 800 tokens | 0.7 reported |
| G5 | False abstention ≤ 10% | 311/322 |
| G6 | Two byte-identical runs and context outputs | Reproduced over all 407 rows and context files in two fresh runs |

The frozen annotation has 213/322 complete representable proofs in top-eight
retrieval and 236/322 in the full history. The 322 answerable cases partition
into 213 representable confirmations in the top eight, 23 representable
confirmations only in the full history, 2 complete but non-representable
proofs, and 84 with absent or incomplete proof. The full-history ceiling is
28/47 for LME and 208/275 for LoCoMo under the v1.1 contract. Topics such as
selective activation, free-text entailment, and the v1.2 protocol remain open.
See the [pilot audit](docs/V2_RC4_PILOT.md).

The software license is [RRNCL v1.0](LICENSE). Before archiving, select the
custom RRNCL in the Zenodo draft and verify the displayed license and source
commit. A DOI belongs to the verified archival record.
