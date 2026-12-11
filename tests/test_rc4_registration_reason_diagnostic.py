"""Synthetic controls for the diagnostic proof check, with no pilot inputs."""

import importlib
import os
from pathlib import Path
import re
import sys

import pytest


QUESTION = "Why did Iris enroll for the course concerning solar cells?"
EVENT = "I enrolled for a course about solar cells."
REASON = "I did so to study panel efficiency."


@pytest.fixture
def diagnostic(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("evaluate_rc4_speaker_binding")


def tokenize(text):
    return re.findall(r"[a-z]+", text.casefold())


def reason_check(diagnostic, question, phrases, speakers):
    turns = [[{"speaker": speaker, "text": " ".join(
        phrase["texto"] for phrase in phrases if phrase["turno"] == i
    )} for i, speaker in enumerate(speakers)]]
    check, _ = diagnostic._registration_reason(question, [phrases], turns, tokenize, tokenize)
    return check


@pytest.mark.parametrize(
    ("question", "texts", "turn_ids", "speakers", "expected"),
    [
        (QUESTION, [EVENT, REASON], [0, 0], ["Iris"], 1),
        (QUESTION, [EVENT, "That was because I needed lab credit."], [0, 0], ["Iris"], 1),
        (QUESTION, [EVENT, "By doing so, I hoped to study panel efficiency."], [0, 0], ["Iris"], 1),
        (QUESTION, ["I enrolled for a course about solar cells because I needed lab credit."],
         [0], ["Iris"], 0),
        (QUESTION, [EVENT, "I hoped to study panel efficiency."], [0, 0], ["Iris"], None),
        (QUESTION, ["I enrolled for a course about wind turbines.", REASON], [0, 0], ["Iris"], None),
        (QUESTION, [EVENT, REASON], [0, 0], ["Irene"], None),
        (QUESTION, [EVENT, REASON], [0, 1], ["Iris", "Iris"], None),
        (QUESTION, [EVENT, REASON], [0, 1], ["Iris", "Irene"], None),
        (QUESTION, [EVENT], [0], ["Iris"], None),
        ("Why did she enroll for the course concerning solar cells?", [EVENT, REASON], [0, 0], ["Iris"], None),
        ("Why did Iris enroll for the course concerning solar cells on Tuesday?", [EVENT, REASON], [0, 0],
         ["Iris"], None),
        ("Why did Iris enroll for the course concerning solar cells on Tuesday?",
         ["I enrolled for a course about solar cells on Tuesday.", REASON], [0, 0], ["Iris"], None),
        ("Why did Iris enroll for the course about solar cells after school?",
         ["I enrolled for a course regarding solar cells after school.", REASON], [0, 0], ["Iris"], None),
        (QUESTION, [EVENT, "I did so to study panel efficiency but that was a cover story."],
         [0, 0], ["Iris"], None),
        (QUESTION, ["I enrolled for a course about solar cells because I needed lab credit "
                    "although that explanation was invented."], [0], ["Iris"], None),
        ("Why did Iris enroll for the course concerning butterfly migration?",
         ["I enrolled for a course about butterfly migration.", "I did so to study butterfly populations."],
         [0, 0], ["Iris"], 1),
        (QUESTION, [EVENT, "That was because I."], [0, 0], ["Iris"], None),
        (QUESTION, [EVENT, 'That was because I heard "lab credit".'], [0, 0], ["Iris"], None),
        (QUESTION, [EVENT, "The class looked difficult.", REASON], [0, 0, 0], ["Iris"], None),
        (QUESTION, ["I enrolled for a course about solar cells but stayed home because I was sick."],
         [0], ["Iris"], None),
    ],
)
def test_reason_requires_bound_event_and_motivation(diagnostic, question, texts, turn_ids, speakers, expected):
    phrases = [{"texto": text, "turno": turn} for text, turn in zip(texts, turn_ids)]
    check = reason_check(diagnostic, question, phrases, speakers)
    assert check({"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}) == expected


def test_valid_motive_with_contrast_is_outside_supported_grammar(diagnostic):
    # The second clause does not undermine the stated motive. The diagnostic
    # abstains because it cannot verify how the two clauses relate.
    text = "I enrolled for a course about solar cells because I needed lab credit although the course was hard."
    check = reason_check(diagnostic, QUESTION, [{"texto": text, "turno": 0}], ["Iris"])
    assert check({"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}) is None


@pytest.mark.parametrize("question", [
    "When did Iris enroll for the course concerning solar cells?",
    "Why did Iris enroll for the course about solar cells, after Irene left?",
])
def test_questions_outside_the_grammar(diagnostic, question):
    assert reason_check(diagnostic, question, [{"texto": EVENT, "turno": 0}], ["Iris"]) is None


def test_original_role_gate_and_two_raw_witnesses(diagnostic):
    phrases = [{"texto": EVENT, "turno": 0}, {"texto": REASON, "turno": 0}]
    check = reason_check(diagnostic, QUESTION, phrases, ["Iris"])
    triple = {"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}

    def original(request, triple, paraphrases, *, ablate=None):
        return {"matched": bool(request["object_supported"]), "reason": "roles"}

    before = diagnostic._match_with_constraints(original, [phrases], (), True, tokenize)
    after = diagnostic._match_with_constraints(original, [phrases], (), True, tokenize, reason_phrase=check)
    assert not before({"object_supported": True}, triple, {})["matched"]
    assert not after({"object_supported": False}, triple, {})["matched"]
    assert not after({"object_supported": True}, {**triple, "s": ["irene"]}, {})["matched"]
    assert after({"object_supported": True}, triple, {})["matched"]

    result = {"witness": {"session": 0, "phrase": 0, "triple": triple},
              "items": [{"session_index": 0, "phrase": 0, "text": EVENT}]}
    assert diagnostic._include_reason_witness(result, [phrases], check)
    assert result["items"] == [
        {"session_index": 0, "phrase": 0, "text": EVENT},
        {"session_index": 0, "phrase": 1, "text": REASON},
    ]


@pytest.mark.parametrize("speaker, expected", [("Iris", None), ("Irene", 1)])
def test_event_identity_across_sessions(diagnostic, speaker, expected):
    complete = "I enrolled for a course about solar cells. " + REASON
    turns = [[{"speaker": "Iris", "text": complete}],
             [{"speaker": speaker, "text": EVENT}]]
    sessions = [
        [{"texto": EVENT, "turno": 0}, {"texto": REASON, "turno": 0}],
        [{"texto": EVENT, "turno": 0}],
    ]
    check, ambiguous = diagnostic._registration_reason(QUESTION, sessions, turns, tokenize, tokenize)
    assert ambiguous == (speaker == "Iris")
    assert check({"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}) == expected


def test_repeated_mentions_needing_coreference_abstain(diagnostic):
    # These are two retellings of one event in the fixture. The text alone
    # does not establish that identity, so the diagnostic also abstains here.
    phrases = [{"texto": text, "turno": turn}
               for turn in range(2) for text in (EVENT, REASON)]
    check = reason_check(diagnostic, QUESTION, phrases, ["Iris", "Iris"])
    assert check({"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}) is None


@pytest.fixture
def replay_with_frozen_worker(diagnostic, monkeypatch):
    lab = os.environ.get("RC4_LAB_DIRECTORY")
    if not lab:
        pytest.skip("set RC4_LAB_DIRECTORY to replay synthetic turns with the frozen worker")
    monkeypatch.syspath_prepend(lab)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    worker = importlib.import_module("compreensao_worker")
    assembly = importlib.import_module("assembly")
    common = importlib.import_module("compreensao_common")

    def normalize(text):
        return tuple(common.stem(word) for word in common.tokenize(text) if word not in common.STOPWORDS)

    original_resolver = worker.resolve_pronouns_in_triples

    def bind(triples, links):
        return [diagnostic._bind_speaker(triple, ["iris"]) for triple in original_resolver(triples, links)]

    monkeypatch.setattr(worker, "resolve_pronouns_in_triples", bind)
    original_match = assembly.match_triple

    def replay(
        question, turns_text, *, linked=True, anticipation=False, object_topic=False, object_paraphrase=False, request=None,
    ):
        turns = [[{"text": text, "speaker": "Iris"} for text in turns_text]]
        sessions = [worker.sessions_from_turns(turns[0])]
        request = request or {"relation": {"S": ["Iris"], "P": "sign up", "O": ["course"]}}
        check, _ = diagnostic._registration_reason(question, sessions, turns, common.tokenize, normalize)
        topic = diagnostic._topic(question, normalize)
        if anticipation:
            check = diagnostic._anticipation_control(sessions, turns, topic, common.tokenize, normalize)
        monkeypatch.setattr(assembly, "match_triple", diagnostic._match_with_constraints(
            original_match, sessions, topic,
            bool(diagnostic._REASON_QUESTION.match(question)), normalize,
            reason_phrase=check if linked else None, object_topic=object_topic, object_paraphrase=object_paraphrase,
        ))
        result = worker.verify_question(question, sessions, request)
        if linked and check:
            diagnostic._include_reason_witness(result, sessions, check)
        evidence = [(item["phrase"], item["text"]) for item in result["items"]]
        assert all(sessions[0][index]["texto"] == text for index, text in evidence)
        return evidence

    return replay


@pytest.mark.parametrize(
    ("turns_text", "linked", "expected"),
    [
        (["I signed up for a course about solar cells. " + REASON], False, []),
        (["I signed up for a course about solar cells. " + REASON], True, [0, 1]),
        (["I signed up for a course about solar cells.", REASON], True, []),
        (["I signed up for a course about solar cells. I hoped to study panel efficiency."], True, []),
        (["I signed up for a course about solar cells. "
          "I did so to study panel efficiency but that was a cover story."], True, []),
        pytest.param(
            ["I signed up for a course about solar cells. " + REASON,
             "I signed up for a course regarding solar cells. That was because I needed lab credit."],
            True, [], id="two-same-topic-events-with-different-motives",
        ),
        pytest.param(
            ["I enrolled for a course about solar cells.",
             "I signed up for a course regarding solar cells. " + REASON],
            True, [], id="second-plausible-event-without-a-motive",
        ),
        pytest.param(
            ["I signed up for a workshop about solar cells. That was because I wanted lab credit.",
             "I signed up for a course concerning solar cells. " + REASON],
            True, [2, 3], id="same-topic-different-event-object",
        ),
        (["I signed up for a course about wind turbines. I did so to test generators.",
          "I signed up for a course regarding solar cells. "
          "By doing so, I hoped to study panel efficiency."], True, [2, 3]),
        (["I signed up for a course about wind turbines. I did so to test generators.",
          "I signed up for a course about solar cells. " + REASON], True, [2, 3]),
    ],
)
def test_frozen_worker_with_synthetic_turns(replay_with_frozen_worker, turns_text, linked, expected):
    question = "Why did Iris sign up for the course concerning solar cells?"
    evidence = replay_with_frozen_worker(question, turns_text, linked=linked)
    assert [index for index, _ in evidence] == expected


PARAPHRASED_EVENT = "I signed up for a course about solar cells."


@pytest.mark.parametrize("question", [
    "What prompted Iris to sign up for the course concerning solar cells?",
    "What motivated Iris to sign up for the course about solar cells?",
    "What led Iris to sign up for the course regarding solar cells?",
])
@pytest.mark.parametrize("turns_text, expected", [
    pytest.param([PARAPHRASED_EVENT], [], id="event-only"),
    pytest.param([PARAPHRASED_EVENT, REASON], [], id="motivation-crosses-turns"),
    pytest.param(
        [f"{PARAPHRASED_EVENT} {REASON}"], [(0, PARAPHRASED_EVENT), (1, REASON)],
        id="two-original-evidence-phrases",
    ),
])
def test_causal_paraphrase_requires_linked_motivation(replay_with_frozen_worker, question, turns_text, expected):
    assert replay_with_frozen_worker(question, turns_text) == expected


def test_causal_paraphrase_with_unresolved_qualifier_abstains(replay_with_frozen_worker):
    question = "What prompted Iris to sign up for the course about solar cells, with Lena?"
    evidence = replay_with_frozen_worker(question, [
        "I signed up for a course about solar cells with Lena because I needed lab credit.",
    ])
    assert evidence == []


def test_causal_paraphrase_with_wrong_speaker_abstains(replay_with_frozen_worker):
    question = "What prompted Irene to sign up for the course about solar cells?"
    assert replay_with_frozen_worker(question, [f"{PARAPHRASED_EVENT} {REASON}"]) == []


def test_anticipation_with_explicit_cause_links_to_registration(replay_with_frozen_worker):
    question = "Why did Iris sign up for the course concerning solar cells?"
    motive = "I can't wait to study panel efficiency, which is why I signed up."
    assert replay_with_frozen_worker(question, [f"{PARAPHRASED_EVENT} {motive}"]) == [
        (0, PARAPHRASED_EVENT), (1, motive),
    ]


@pytest.mark.parametrize("motive", [
    "Can't wait to learn French for my trip.",
    "I can't wait to study panel efficiency.",
    "I can't wait to study panel efficiency, which is why I joined the club.",
])
def test_anticipation_without_explicit_event_link_still_abstains(replay_with_frozen_worker, motive):
    question = "Why did Iris sign up for the course concerning solar cells?"
    assert replay_with_frozen_worker(question, [f"{PARAPHRASED_EVENT} {motive}"]) == []


def test_anticipation_ablation_can_accept_unrelated_intent(replay_with_frozen_worker):
    question = "Why did Iris sign up for the course concerning solar cells?"
    unrelated = "Can't wait to learn French for my trip."
    assert replay_with_frozen_worker(question, [f"{PARAPHRASED_EVENT} {unrelated}"], anticipation=True) == [
        (0, PARAPHRASED_EVENT), (1, unrelated),
    ]
    assert replay_with_frozen_worker(question, [PARAPHRASED_EVENT, unrelated], anticipation=True) == []
    assert replay_with_frozen_worker(question, [
        f"I signed up for a course about wind turbines. {unrelated}",
    ], anticipation=True) == []


@pytest.mark.parametrize(("companion", "event", "expected"), [
    pytest.param("Leo", "I signed up together with Leo for a course about solar cells.", True, id="named-companion"),
    pytest.param("pets", "I signed up alongside my pets for a course about solar cells.", True, id="stated-category"),
    pytest.param("Leo", "I signed up for a course about solar cells with Leo.", False, id="ambiguous-attachment"),
    pytest.param("pets", "I signed up for a course about solar cells with pets.", False, id="category-in-topic"),
    pytest.param("Leo", "I signed up together with Lia for a course about solar cells.", False, id="wrong-companion"),
    pytest.param("Leo", "I signed up with Leo for a course about solar cells.", False, id="possible-registrar"),
    pytest.param("Leo", PARAPHRASED_EVENT, False, id="missing-companion"),
])
def test_companion_role_needs_its_own_event_slot(replay_with_frozen_worker, companion, event, expected):
    question = f"Why did Iris sign up for the course concerning solar cells with {companion}?"
    assert replay_with_frozen_worker(question, [f"{event} {REASON}"]) == (
        [(0, event), (1, REASON)] if expected else []
    )


def test_different_explicit_companions_distinguish_event_mentions(replay_with_frozen_worker):
    question = "What prompted Iris to sign up for the course concerning solar cells with Leo?"
    event = "I signed up together with Leo for a course about solar cells."
    assert replay_with_frozen_worker(question, [
        "I signed up together with Lia for a course about solar cells. That was because I wanted lab credit.",
        f"{event} {REASON}",
    ]) == [(2, event), (3, REASON)]


def test_unresolved_companion_can_still_be_a_competing_event(replay_with_frozen_worker):
    question = "Why did Iris sign up for the course about solar cells with Leo?"
    event = "I signed up together with Leo for a course about solar cells."
    assert replay_with_frozen_worker(question, [PARAPHRASED_EVENT, f"{event} {REASON}"]) == []


def test_companion_binding_with_space_before_question_mark(replay_with_frozen_worker):
    question = "Why did Iris sign up for the course about solar cells with Leo ?"
    event = "I signed up for a course about solar cells with Leo."
    assert replay_with_frozen_worker(question, [f"{event} {REASON}"]) == []


DATED_QUESTION = "Why did Iris sign up on 2025-03-04 for the course concerning solar cells?"
DATED_EVENT = "I signed up on 2025-03-04 for a course about solar cells."


@pytest.mark.parametrize(("question", "source"), [
    pytest.param(DATED_QUESTION, "I signed up for a course about solar cells because I wanted lab credit.",
                 id="date-missing"),
    pytest.param(DATED_QUESTION,
                 "I signed up on 2025-03-05 for a course about solar cells because I wanted lab credit.",
                 id="a-different-date"),
    pytest.param(DATED_QUESTION, "I signed up for a course about solar cells because I had a lab on 2025-03-04.",
                 id="date-of-motive-only"),
    pytest.param(DATED_QUESTION, "I signed up for a course about solar cells on 2025-03-04 because I wanted credit.",
                 id="late-date-attachment-ambiguous"),
    pytest.param(DATED_QUESTION.replace("2025-03-04", "2025-02-30"),
                 "I signed up on 2025-02-30 for a course about solar cells because I wanted lab credit.",
                 id="invalid-date"),
    pytest.param(DATED_QUESTION.replace("2025-03-04", "Tuesday"),
                 "I signed up for a course about solar cells because I wanted lab credit.",
                 id="weekday-without-resolved-date"),
])
def test_dated_question_requires_explicit_event_date(replay_with_frozen_worker, question, source):
    assert replay_with_frozen_worker(question, [source]) == []


def test_explicit_date_distinguishes_registrations(replay_with_frozen_worker):
    other_date = "I signed up on 2025-03-05 for a course about solar cells because I wanted lab credit."
    evidence = replay_with_frozen_worker(DATED_QUESTION, [other_date, f"{DATED_EVENT} {REASON}"])
    assert evidence == [(1, DATED_EVENT), (2, REASON)]


def test_dated_causal_paraphrase_keeps_companion_and_motive(replay_with_frozen_worker):
    question = "What led Iris to sign up on 2025-03-04 for the course about solar cells with Leo?"
    event = "I signed up on 2025-03-04 together with Leo for a course about solar cells."
    assert replay_with_frozen_worker(question, [f"{event} {REASON}"]) == [(0, event), (1, REASON)]


@pytest.mark.parametrize("other_event", [
    PARAPHRASED_EVENT,
    "I signed up on Tuesday for a course about solar cells.",
    "I signed up for a course about solar cells on 2025-03-04.",
])
def test_unresolved_date_can_still_leave_a_competing_event(replay_with_frozen_worker, other_event):
    assert replay_with_frozen_worker(DATED_QUESTION, [other_event, f"{DATED_EVENT} {REASON}"]) == []


def test_session_date_cannot_supply_registration_date(diagnostic):
    phrases = [[{"texto": PARAPHRASED_EVENT, "turno": 0}, {"texto": REASON, "turno": 0}]]
    turns = [[{"speaker": "Iris", "text": f"{PARAPHRASED_EVENT} {REASON}", "session_date": "2025-03-04"}]]
    check, ambiguous = diagnostic._registration_reason(DATED_QUESTION, phrases, turns, tokenize, tokenize)
    assert check is not None and not ambiguous
    assert check({"session": 0, "phrase": 0, "s": ["iris"], "polarity": "affirmative"}) is None


OBJECT_TOPIC_QUESTION = "Did Iris sign up for a course about solar cells?"


@pytest.mark.parametrize("phrase", [
    "I signed up for a course about wind turbines and talked about solar cells.",
    "I signed up for a course and I pontificated about solar cells.",
    "I signed up for a course because I care about solar cells.",
])
def test_topic_requires_attachment_to_matching_event(replay_with_frozen_worker, phrase):
    assert replay_with_frozen_worker(OBJECT_TOPIC_QUESTION, [phrase], linked=False) == [(0, phrase)]
    assert replay_with_frozen_worker(OBJECT_TOPIC_QUESTION, [phrase], linked=False, object_topic=True) == []


def test_topic_bound_to_requested_object_survives_other_clause(replay_with_frozen_worker):
    phrase = "I signed up for a course about solar cells and talked about wind turbines."
    assert replay_with_frozen_worker(OBJECT_TOPIC_QUESTION, [phrase], linked=False, object_topic=True) == [(0, phrase)]


def test_topic_can_be_a_predicate_preposition_complement(replay_with_frozen_worker):
    question = "Did Iris talk about solar cells?"
    phrase = "I talked about solar cells after class."
    request = {"relation": {"S": ["Iris"], "P": "talk about", "O": ["solar cells"]}}
    assert replay_with_frozen_worker(
        question, [phrase], linked=False, object_topic=True, request=request,
    ) == [(0, phrase)]


def test_topic_binding_abstains_when_the_object_anchor_is_only_a_paraphrase(replay_with_frozen_worker):
    phrase = "I signed up for a class about solar cells."
    request = {
        "relation": {"S": ["Iris"], "P": "sign up", "O": ["course"]},
        "paraphrases": {"course": ["class"]},
    }
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [phrase], linked=False, request=request,
    ) == [(0, phrase)]
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [phrase], linked=False, object_topic=True, request=request,
    ) == []


REGISTRATION_OBJECT_PARAPHRASES = {
    "relation": {"S": ["Iris"], "P": "sign up", "O": ["course"]},
    "paraphrases": {"course": ["class", "concert"]},
}


def test_registered_class_can_ground_the_requested_course_topic(replay_with_frozen_worker):
    phrase = "I signed up for a class about solar cells."
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [phrase], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == [(0, phrase)]


@pytest.mark.parametrize("phrase", [
    "I signed up for a concert about solar cells.",
    "I signed up for a course about wind turbines and a class about solar cells.",
    "I signed up for a course and pontificated about a class about solar cells.",
    "I signed up for a class about solar cells; the class was only a demonstration.",
])
def test_proposal_alone_cannot_supply_the_object_anchor(replay_with_frozen_worker, phrase):
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [phrase], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == []


def test_variant_topic_must_still_be_stated_for_the_right_speaker(replay_with_frozen_worker):
    question = "Did Irene sign up for a course about solar cells?"
    phrase = "I signed up for a class about solar cells."
    request = {
        **REGISTRATION_OBJECT_PARAPHRASES,
        "relation": {"S": ["Irene"], "P": "sign up", "O": ["course"]},
    }
    assert replay_with_frozen_worker(
        question, [phrase], linked=False, object_topic=True, object_paraphrase=True, request=request,
    ) == []


def test_registration_topic_paraphrase_does_not_waive_the_reason(replay_with_frozen_worker):
    question = "Why did Iris sign up for a course about solar cells?"
    event = "I signed up for a class about solar cells"
    assert replay_with_frozen_worker(
        question, [event + "."], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == []
    sentence = event + " because I wanted lab credit."
    assert replay_with_frozen_worker(
        question, [sentence], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == [(0, sentence)]


def test_approved_spellings_count_as_competing_objects(replay_with_frozen_worker):
    sentence = "I signed up for a class about solar cells and a course about solar cells."
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [sentence], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == []


def test_lexical_proposal_can_accept_the_wrong_activity(replay_with_frozen_worker):
    sentence = "I signed up for a concert about solar cells."
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [sentence], linked=False, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == [(0, sentence)]
    assert replay_with_frozen_worker(
        OBJECT_TOPIC_QUESTION, [sentence], linked=False, object_topic=True,
        object_paraphrase=True, request=REGISTRATION_OBJECT_PARAPHRASES,
    ) == []
