# Memoria.ia RC4 pilot audit

The 407-question manifest and frozen annotations come from the research
baseline at commit `d8f2ad57aa8677b7ee369b5e9dce76257f5de1d3`. The dataset,
private annotations, and per-question results live with the research
artifacts. This repository contains the aggregate audit and release criteria.

## Reproduction

Run `python scripts/audit_rc4_pilot.py --lab-directory PATH` against the
frozen `experiments/teste2` directory to validate manifest coverage, reconcile
the evidence ceiling, compare serialized runs, and summarize the recorded
counter-tests. Running the research fixture runner twice checks matcher
replay independently of the stored report. Both fresh fixture runs passed
21/21 with identical result bytes. Across the four frozen counter-test runs,
all 79 abstention rows have a corresponding empty context file. These
artifacts contain results. Replaying the counter-tests requires the exact
altered requests or the versioned generator that produced them.

The original dataset inputs matched all 407 manifest SHA-256 entries. Two
fresh Phase A runs over the full histories reproduced the frozen output SHA-256
`ce2075b074445df593ac168e82760392bf9c841c9fbdf481b7c0b9ead72bda7a` and
identical context output files for all 407 questions. The independent scorer
reported the same G1–G6 results, including the three failures, using the
original automatic requests. The replay cached pure lexical functions without
changing input rows or proof rules.

The structured API verifier uses a separate rule and can be checked with
`python -m pytest -q tests/test_product_evidence_v1_candidate.py`.

## Session timestamps and quantities

Pass `--dataset-directory PATH` to the audit script to compare annotated
session-date cases with the original split input. The file checksum must
match the frozen manifest. The diagnostic uses the dataset's labelled turns
after the run. It cannot count as an automatic answer or a G2 gain.

| Diagnostic across the six date cases | Recorded cases |
| --- | ---: |
| Event time requires evidence beyond the session timestamp | 4 |
| Labelled media turn agrees with the question's speaker and session date | 1 |
| Labelled media turn contradicts the question's speaker | 1 |

One labelled session is outside the top eight. The matching media turn shares
its date and speaker with another media turn in the same session. The session
date is an anchor for when the message was shared. It neither identifies the
intended media item by itself nor dates a past event described in a message.
The speaker mismatch is a candidate label defect. Keep it visible in a label
audit while retaining the original cohort and thresholds for comparison.

The structured calculation verifier accepts an explicit stored operand list
and replays exact sums or ordered differences over verified quantities of
the same unit. Its proof cites the plan and the quantities. The calculation
does not validate entity identity, temporal scope, or the completeness of
the operand list in natural language. In a retrospective diagnostic, five of
the eight flagged LongMemEval-S arithmetic cases returned the expected value
using plans and operands prepared by an agent with access to the annotations.
Each cited source span replayed byte for byte against the frozen UTF-8
witness interval. The other three
were left unformalized because a minimum sale price, cross-session item
identity, or total listened-episode count was unresolved. This diagnostic
does not measure automatic extraction or alter the pilot score. Even an
optimistic recovery of all eight cases would raise the v1.1 LongMemEval-S
ceiling from 28/47 to at most 36/47, below the required 44/47.

## Protocol v1.2 decisions for follow-up experiments

- An exclusion-based negative answer requires evidence for explicit identity,
  the same event and roles, and uniqueness of the disputed role for that
  event. Keep this rule experimental while the two proposed label changes
  are adjudicated. The production structured verifier supports an explicit
  negative assertion under `structured-assertion-v1`.
- Classify an absent date as an incomplete proof when other premises are
  observed. The six affected frozen records currently carry zero witness
  spans. Review and attach their existing source spans before reclassifying
  them. A metadata timestamp can qualify only under a defined, auditable
  rule binding it to the same event, with the authorized source and its
  provenance identified. Keep the original v1.1 annotation immutable.
- Require support for every element of a list. Record the existence of a
  complete proof separately from the limit on how many passages this verifier
  can combine. Applying the two-passage limit to the one previously counted
  five-passage composition would lower the representable LoCoMo ceilings to
  184/275 for top-eight retrieval and 207/275 for full history. Confirm these
  fields case by case before adopting v1.2 totals.

Missing natural-language rules include session date resolution, grounding
numeric operands, composition beyond two sentences, temporal proximity and
time differences, domain-specific causal rules, cross-session coreference,
appositive identity, counterfactuals, and cross-session plan identity. Each
requires a versioned definition and supported operands before it can enter a
proof. The research inventory retains dates subtraction, buy/sell inversion,
and counting.

## Release criteria

Use the pre-registered thresholds, including exact G2 denominators, and
report raw G1 separately from audited label disagreements. G1 permits at
most 8 of the 85 unanswerable cases. The presence of a plausible source
passage in an unanswerable case is a label-audit outcome. The observed raw
output rate is a separate measurement.

The Passo 0 diagnostics give the verifier prepared premises (P0-V) and the
extractor the annotated passages (P0-E) in separate runs. Both are diagnostic
controls. In a direct-triple diagnostic on the 236 representable full-history
cases, the extractor produced at least one triple in 235 cases when given
only annotated passages. The original automatic request matched a triple in
5/28 LME and 2/208 LoCoMo cases. These counts establish extraction activity,
with no claim that an extracted triple expresses the correct premise. P0-V
requires a normalized premise export with typed roles and polarity. The frozen
file stores passages and a small set of rule links rather than a compatible
premise set.

## Paired request diagnostic

Run `python scripts/diagnose_rc4_request_matching.py --lab-directory PATH`
using the frozen lab files and the `nltk` stemmer. The script checks the
original extractor and matcher hashes, extracts once from the annotated
witness passages, and evaluates each triple set through four request
projections. It retains automatic polarity and the existing paraphrase table.
It leaves source speaker attribution unresolved and excludes 36 cases that
cannot be paired under the projection, including requests with additional
roles, temporal scopes, or invalid request fields. An annotation's predicate
and roles can reflect its author's knowledge of the source passage.

| Direct match against annotated passages | LongMemEval-S (22) | LoCoMo (178) |
| --- | ---: | ---: |
| Automatic request | 3 | 2 |
| Replace predicate only | 3 | 2 |
| Replace subject and object roles only | 0 | 2 |
| Replace predicate and roles | 1 | 2 |
| Any of the four arms | 4 | 4 |

The extractor returned at least one triple in 199 of the 200 paired cases.
At least one triple shared a verb head with the automatic request in 88 cases.
With the predicate check removed for diagnosis, only 15 cases still matched
roles and polarity. Substituting both the annotated predicate and roles
lost all five original matches and found three different ones. These counts
measure lexical compatibility. They do not certify the extracted premises,
and they leave the automatic G1–G6 results intact. The next control needs
source-bound participants and prepared typed premises to distinguish weak
role binding from errors in the extracted spans. This projection is a
different experiment from the reserved human-annotated four-arm design.

### Speaker binding control

Add `--dataset-directory PATH` to replay the 178 paired LoCoMo cases against
the original conversations. The conversation checksum must match the frozen
manifest. The control replaces an extracted role consisting solely of `I` or
`me` with the speaker's name when the witness bytes occur at the recorded
position inside a single turn. Turns with double quotation marks are excluded
from that binding. Other pronouns and unresolved spans retain their original
tokens. This control keeps the automatic request, the extracted triples and
the matcher fixed apart from the explicitly bound roles.

Of 222 annotated spans, 161 could be anchored to a turn under this rule.
Binding changed extracted roles in 32 questions. Direct matches rose from
2/178 to 8/178. Six questions gained a lexical match and both earlier matches
held. A negative control assigned each bound role to the other participant
and matched only the two earlier cases. The inputs use annotated passages,
so these numbers do not establish
valid entailment, end-to-end recall, or a change in any release gate. In
particular, a speaker label alone cannot resolve first-person references in
reported speech without quotation marks.

### Speaker binding in full conversations

Run `python scripts/evaluate_rc4_speaker_binding.py --lab-directory PATH
--dataset-directory PATH` to replay the original selection pipeline on all
357 LoCoMo questions. The baseline and both speaker arms receive the same
automatic requests and full histories. The intervention uses the turn
metadata after the original coreference stage. Reference labels enter only
the scoring step. The runner validates the frozen source checksums and checks
the baseline abstentions and reasons against the recorded run.

Selection is evaluated against both the labelled session and the exact
labelled turn. A hit on either measure indicates agreement with a dataset
label. It does not establish entailment or correctness of a generated answer.
The control covers LoCoMo only and leaves the global RC4 gates unchanged.

| Metric | Baseline | Recorded speaker | Swapped speaker |
| --- | ---: | ---: | ---: |
| Labelled witness session among 275 answerable questions | 1 | 7 | 1 |
| Exact labelled turn among 275 answerable questions | 1 | 7 | 1 |
| Items from labelled sessions / emitted items on answerable questions | 1/6 | 7/17 | 1/12 |
| Abstentions among 275 answerable questions | 270 | 259 | 264 |
| Emissions among 82 labelled unanswerable questions | 0 | 1 | 0 |

The recorded-speaker arm added 12 emissions and preserved the five baseline
emissions. Six of the additional emissions correspond to six additional
labelled turns. The other-speaker control added six emissions with the same
one labelled turn as the baseline. Two independent executions reproduced
all aggregate counts and selected-evidence hashes. G2 counts labelled
sessions. The recorded-speaker arm reaches 7/275 on that measure, below the
unchanged LoCoMo minimum of 211/275.

The additional emission on a labelled unanswerable question was unsupported.
The request representation kept the person, registration predicate, and
generic workshop object. It dropped both the requested causal explanation
and the workshop subject. The witness concerns registration for a different
workshop. The speaker binding is consistent with the source; the evidence
for the qualified object and for the reason is missing. Keep this failure
visible when evaluating a request representation that preserves qualifiers
and the question's answer type.

### Topic constraints and explicit reasons

Add `--question-constraints` to the full-conversation replay. The topic
control reads the qualifier introduced by `about`, `concerning`, or
`regarding` in the question. It checks ordered, stemmed terms after the
same class of marker in the selected phrase. The reason control recognizes
questions starting with `why` or `what is/was the reason` and requires an
explicit reason or purpose marker with at least two content tokens in the
same phrase. Both controls run at candidate matching time so the search can
continue to later passages. The experiment holds speakers, requests, and
scoring labels fixed. Topic rules applied to 18 questions, reason rules to
12, and both applied to 2.

| Condition | Exact labelled turns (275 answerable) | Abstentions (275 answerable) | Emissions (82 labelled unanswerable) |
| --- | ---: | ---: | ---: |
| Recorded speaker | 7 | 259 | 1 |
| Keep topic | 7 | 259 | 0 |
| Require an explicit reason marker | 6 | 260 | 0 |
| Keep topic and require a marker | 6 | 260 | 0 |

The topic constraint suppressed the observed wrong-workshop emission while
retaining all seven labelled-turn hits. The reason constraint also suppressed
that emission and discarded one labelled-turn hit. In the discarded hit,
the speaker described what she hoped to learn in the next sentence of the
same turn. The failure case informed
the experiment, so this result needs independent validation. The topic check
uses limited wording and may miss paraphrases. A reason marker can miss
implicit explanations and does not establish a causal relation on its own.
The experiment measures evidence selection only and leaves the production
architecture, the frozen baseline, and the RC4 acceptance thresholds intact.

### Explicit motivation in the next sentence

The same `--question-constraints` replay adds a registration-reason arm.
For its restricted question form, the candidate must pass the existing
predicate and role check and independently bind the named speaker, event
object, and complete topic. The motivation must follow the event directly
in the same sentence or use an explicit reference back to the event in the
next sentence of the same turn. A match through the latter path keeps both
original sentences and their source coordinates. A stand-alone expression
of intent can occur alongside an unrelated event, so adjacency alone does
not qualify. The rest of the cohort uses the topic-and-reason control.

| LoCoMo condition | Exact labelled turns / 275 | Abstentions / 275 | Emissions / 82 labelled unanswerable |
| --- | ---: | ---: | ---: |
| Frozen baseline | 1 | 270 | 0 |
| Swapped speaker | 1 | 264 | 0 |
| Recorded speaker | 7 | 259 | 1 |
| Topic only | 7 | 259 | 0 |
| Topic and same-sentence reason | 6 | 260 | 0 |
| Explicit registration reason | 6 | 260 | 0 |

Two LoCoMo replays produced identical reports. The new arm routed 2 of 357
questions to the registration check, recovered no adjacent motivation in the
pilot, and kept the same selected evidence as the topic-and-reason control.
It still misses the previously recovered labelled turn when its next
sentence expresses what the speaker hoped to learn without a recognized
explicit link. Six of 16 emitted passages on answerable questions came
from labelled sessions. The 260 abstentions are counted against
answerability labels. That count includes cases with incomplete evidence.

Run the agent-authored synthetic controls with
`RC4_LAB_DIRECTORY=PATH python -m pytest -q tests/test_rc4_registration_reason_diagnostic.py`.
The frozen worker recovers both source phrases for an explicit linked
purpose that the earlier matcher misses. The controls also check different
topics for the same speaker, wrong or unresolved identity, missing roles
or motives, unlinked intent, and a motivation in another turn. The
registration grammar is narrow and retrieval still depends on the frozen
extractor and request matcher.

**Understanding.** The synthetic cases test preservation of the requested
topic, type of answer, and relation to the event. Pilot turn hits measure
evidence retrieval. **Semantic correctness.** The synthetic expectations
check the supported relation for the controlled texts. This experiment has
no independent adjudication of pilot entailment or answer correctness.
The pilot cohorts, original labels, author attributions, and release
thresholds remain fixed.

### Temporal attachment and contrasted motives

At `c2456c4`, literal backspace characters disabled the word boundaries
in the topic and motive checks. New agent-authored controls reproduced
five unsupported acceptances across four distinct cases. Two matched
temporal phrases as though the event's time were established, and two
accepted a motive despite the speaker disavowing it. The frozen worker
also reproduced the second-sentence failure end to end.

Restoring the word boundaries makes all five checks abstain. A distinct
legitimate contrast still causes a conservative abstention. The tests keep
that known miss visible. Positive controls retain a topic with the letters
`but` inside a word and a paraphrased explicit motive competing with a
different course from the same speaker.

Two replays across 357 LoCoMo questions produced identical reports and
selection digests, including comparison with the pre-fix arm. Coverage
remained 2/357, and evidence retrieval remained 6/275 labelled turns
against 1/275 in the frozen baseline. The arm retained 260/275 labelled
answerable abstentions and 0/82 labelled unanswerable emissions. The
407-question frozen run and all contexts also reproduced byte for byte.
The synthetic controls establish the selected cases' semantic findings.
Pilot entailment and answer correctness remain unadjudicated.

### Competing event references

At `de96223` the frozen worker returned a cause in two new agent-authored
controls even though the question could refer to either of two matching
registration mentions. One history gave both mentions different motives.
In the other history only one mention supplied a motive. A matching
motive establishes support for the associated event. Event identity still
requires its own evidence.

The diagnostic now checks all sessions for first-person event mentions
matching the named speaker, activity type, and complete topic before
testing any motive. It abstains when multiple mentions fit. Both controls
now return empty context. Matching requires all three fields. Tests
cover partial matches with a different activity type, topic, or recorded
speaker, as well as matching mentions across sessions. Selection of a unique event continues to cite the original
utterances and requires the existing predicate and role check.

A repeated account of one event can cause a conservative abstention.
One control records this limitation. Resolving identity between
retellings requires evidence beyond this diagnostic grammar. The new counts describe controlled semantic errors.
A labelled pilot turn remains a measure of evidence retrieval.

Two fresh LoCoMo replays agreed byte for byte. Among the 357 questions,
2 matched the registration question form and 0 triggered the ambiguity
check. All arm metrics and evidence digests agreed with the preceding
commit. The linked-reason arm recovered 6/275 labelled turns versus
1/275 for the frozen baseline, with 260/275 abstentions on labelled
answerable questions and 0/82 emissions on labelled unanswerable
questions. All 407 frozen Phase A rows and contexts also reproduced
byte for byte.

### Causal question paraphrases

At `35b97dc`, the registration check missed the forms “what prompted”,
“what motivated”, and “what led” followed by a named participant and
a registration action. With a prepared event request, the frozen worker
returned only the registration sentence in nine agent-authored controls.
Six cases lacked a same-turn link and three contained a linked motive
that the selection omitted. A deliberately misprojected request also
returned another person's registration.

The new shapes enter the same diagnostic as the existing why questions.
It checks the named speaker, original predicate and roles, event
uniqueness, activity type, complete topic, and explicit motive. The
replay now preserves both original phrases in all three supported
cases. It abstains in all six cases without an eligible same-turn link
and in the case with a mismatched speaker. An extra companion role
falls outside this grammar and also causes abstention. This limits
coverage even when a broader proof could support an answer.

These controls isolate preservation of the requested answer type and
check the semantics of the authored sources. Their event requests were
prepared for the tests. Automatic projection of the registration
predicate, temporal qualifiers, and additional roles remains outside the
demonstrated capability.

The 357-question LoCoMo replay contained zero questions in the three
new registration forms. Two replays reproduced the prior arm metrics
and evidence digests. The linked-reason arm retained 6/275 labelled-turn
hits, 260/275 abstentions on labelled answerable questions, and 0/82
emissions on labelled unanswerable questions. The frozen baseline
retained 1/275 labelled-turn hits. All 407 Phase A rows and contexts
matched the frozen baseline byte for byte.

### Anticipation and explicit causal links

A comparison of the speaker and reason controls isolated the lost
LoCoMo turn. The labelled turn contains adjacent registration and
anticipation statements. The anticipation has no explicit reference
that makes it the reason for that registration. The question also
specifies a companion role that the lexical topic check does not
independently verify.

The strict registration arm now accepts an anticipation clause ending
in an explicit causal link to the registration, such as an authored
example using “which is why I signed up”. The candidate still requires
a unique event, the recorded speaker, predicate and role agreement,
complete topic, and a following phrase in the same turn. At
`4329fe3`, the frozen worker missed that supported synthetic case.
The new check retains both original phrases. Bare anticipation and
a link naming a different action still yield empty context.

The `unverified_adjacent_anticipation` arm is an ablation of the
topic-and-reason control. It additionally allows a matched event
followed immediately by a bare anticipation in the same recorded
turn. It isolates the retrieval effect of dropping the causal link.
An independent synthetic negative shows that it accepts anticipation
about an unrelated activity even when the speaker and turn agree.
A separate control still abstains when the anticipation is in a
different turn. The ablation cannot establish the requested motive.

Two LoCoMo replays produced identical reports. The ablation applied
to 12 reason questions among the 357 and recovered one additional
labelled turn relative to the topic-and-reason control. It selected
both sentences from that turn. This is agreement with the retrieval
label. The synthetic counterexample shows why the extra hit cannot
be credited as a semantic correction.

| LoCoMo condition | Labelled turns / 275 | Abstentions / 275 | Emissions / 82 labelled unanswerable |
| --- | ---: | ---: | ---: |
| Frozen baseline | 1 | 270 | 0 |
| Topic and same-sentence reason | 6 | 260 | 0 |
| Strict registration reason | 6 | 260 | 0 |
| Unverified adjacent anticipation | 7 | 259 | 0 |

The earlier arms retained their selection digests. The strict grammar
covered 2 questions and found zero new explicit links in the cohort.
The 407-question frozen Phase A replay and its contexts reproduced
byte for byte. Independent semantic adjudication and the release
criteria remain open.

### Companions as an event role

At `c4bdf0c` the registration grammar read a trailing companion as
part of the topic. In agent-authored tests this let two ambiguous
mentions through and missed three supported references. A trailing
“with” phrase can qualify the topic. A bare “with” beside the action
can identify the person handling registration.

The strict arm separates a supported companion form at the end of the
question and requires explicit joint participation attached to the
registration in the source, using “together with” or “alongside”.
The other event fields and same-turn reason still require evidence.
An explicitly different companion distinguishes similar registrations
from the same speaker. A matching event with an unresolved companion
still competes for the reference. The original event and motive
sentences retain their source positions.

Both cases with ambiguous attachment now abstain, including a
spacing variant. The three supported controls return both original
sentences. The authored cases use prepared
event requests and cover an exact name and a literal category. The rule
does not resolve identity across names or infer category membership from
individual descriptions. The anticipation ablation retains its earlier
definition for comparison.

The 357-question LoCoMo replay routed two questions to the strict
grammar and recognized one companion request. That question still
lacked an eligible companion expression and a linked motive. The
strict arm retained 6/275 labelled turns, 260/275 abstentions on
labelled answerable questions, and 0/82 emissions on labelled
unanswerable questions. The frozen baseline retained 1/275 labelled
turns. The anticipation ablation retained 7/275. Two repetitions
agreed on all counts and evidence digests. The frozen 407-question
Phase A replay and contexts also matched byte for byte.

### Event dates and competing registrations

At `9ab432c` a date between the question's registration verb and
object could send the request through the lexical topic-and-reason
control. Six agent-authored cases emitted evidence despite a missing,
different, invalid or unresolved event date. The old selection also
returned the reason for the wrong date when two registrations had the
same speaker, activity and topic.

The strict arm accepts a valid ISO calendar date immediately after
the registration action. The requested date must occur in that
position in the original event sentence. A different explicit date
distinguishes registrations. Undated mentions, weekdays without a
resolved calendar date, and dates attached ambiguously to the topic
can still compete for the event. The rule keeps the same speaker,
companion, predicate, topic, and reason checks. Session timestamps
and dates inside a motive provide no evidence of registration time.

The six unsupported emissions now return empty context. Two authored
positive cases select the two original sentences with a same-turn
reason. One distinguishes similar events by date and the other also
checks a named companion under a causal paraphrase. These controls
use prepared event requests. The grammar excludes other date formats
and relative dates. The separate audit of the six frozen session-date
cases again found four that required separate evidence of event time.

Two 357-question LoCoMo replays found zero registration questions
with a temporal qualifier in this position. The remaining arms and
the strict arm retained their selected-evidence digests. The strict
arm recovered 6/275 labelled turns, with 260/275 abstentions among
labelled answerable questions and 0/82 emissions among labelled
unanswerable questions. The frozen baseline recovered 1/275 labelled
turns. Its full 407-question Phase A replay and contexts reproduced
byte for byte.

### Topic attachment to the matched relation

At `894f698` the lexical topic check could accept topic words from
anywhere in the selected sentence. Three agent-authored tests
reproduced an unsupported acceptance for an event mentioned beside
a different action or a motive. One used a verb outside the frozen
extractor's lexicon, so the unrelated clause also appeared in the
extracted object.

The `topic_bound_to_relation` arm retains the original request,
speaker binding, and reason-marker check. With a topical question,
it requires the requested object term and the ordered words of its
qualifier to occur together in the matched object and the original
sentence. The object term must occur once in the extracted object.
If the matched predicate itself takes the topic as a prepositional
complement, the topic is checked at the start of that complement.
The topic guard abstains for an object supplied through an alias or
pronoun replacement. The earlier arms remain available as controls.

The new arm blocked the three unsupported emissions. Two positive
controls preserved the topic on the requested object and as a direct
prepositional complement. These tests use prepared event requests.
A separate synthetic control measured one conservative abstention
when the frozen matcher accepted a paraphrase of the requested object
but the literal object anchor was absent. Independent verification of
the requested roles and causal link remains necessary.

Two LoCoMo replays agreed byte for byte. The new guard applied to 18
of 357 questions and selected exactly the same evidence as the earlier
topic-and-reason control. It retained 6/275 labelled turns, 260/275
abstentions among labelled answerable questions and 0/82 emissions among
labelled unanswerable questions. The frozen baseline retained 1/275
labelled turns. The 407 frozen Phase A rows and contexts also
reproduced byte for byte. The synthetic changes did not alter the
pilot's evidence retrieval or release criteria.

### Registration object paraphrases

At `530279c` a literal object anchor rejected an authored registration
question when the source used a valid contextual paraphrase. Unrestricted
proposed variants are too permissive. A synthetic control with an incompatible
activity type still passed the whole-sentence topic check when that type was
supplied as a proposed variant.

The `topic_bound_to_registration_paraphrase` arm admits the closed
`course`/`class` pair for an explicit registration with the same predicate
head, provided the original request already proposes that alternate form.
The selected surface must carry the qualifier both in the extracted object and
in the original sentence. It counts both surfaces for uniqueness and preserves
the existing speaker, role, polarity, and reason checks. The literal arm
remains available as a paired control.

Two authored cases recovered the qualified registration, one with a reason
in the event sentence. Controls abstained for the wrong activity, an omitted
reason, another speaker, a topic in another action, and two competing object
mentions. The fixtures use prepared requests. The pair is an experimental
lexical rule for this context. Broader equivalences and identity across
event mentions remain outside its scope.

The frozen LoCoMo replay found 18 topical questions, including 16
with valid requests. None proposed this registration-object pair, so
the new arm reproduced the literal arm's evidence digest on both
runs. It retained 6/275 labelled turns, 260/275 abstentions among
labelled answerable questions, and 0/82 emissions among labelled
unanswerable questions. The frozen baseline recovered 1/275 labelled
turns. Its 407 Phase A rows and context files reproduced byte for byte.
Automatic proposal coverage and independent semantic adjudication
remain open.

The four-arm experiment requires a fixed verifier, the same 60
stratified questions in all arms, requests captured before premises, and an
identified human annotator. Keep automated annotations identified as such.
Measure selective activation with a pre-registered criterion in an isolated
experiment on the 407-question cohort. A publication describing this pilot
as accepted requires its release gates and proof soundness to pass.
