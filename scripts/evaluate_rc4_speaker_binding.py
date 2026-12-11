"""Replay the LoCoMo pilot with experimental speaker and question constraints."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import nullcontext
from datetime import date
from functools import lru_cache
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from audit_rc4_pilot import jsonl
from diagnose_rc4_request_matching import _ENGINE_FILES, _bind_speaker


_FILES = {
    **_ENGINE_FILES,
    "compreensao_worker.py": "85424d103d1a2f27e06fb0e57be15681625221fa7b0a81e8784b83620013e94b",
    "assembly.py": "811bb2f4749710077d50cc567fff6b1eb0b329d9e5ea28e4836239681db94e3f",
    "coref_verify.py": "a9f039bf4ae19d667f9a8f8eea65f6c20f0fe7bec1fa018b100ae19011e57305",
    "compreensao_requests.jsonl": "d1a8d57d8f8658e4391cf34f57129e0b91099605b059db2c081f0489811ff5b3",
    "run-compreensao-fix.jsonl": "ce2075b074445df593ac168e82760392bf9c841c9fbdf481b7c0b9ead72bda7a",
    "teto-manifesto.json": "a0131510c78bf1dc1a57e3066642cc12ec55fbaa35721dd1c72cf2c7b217701f",
}
_ARMS = ("baseline", "source_speaker", "swapped_speaker")
_CONSTRAINT_ARMS = ("keep_topic", "require_reason", "keep_topic_and_reason")
_LINKED_REASON_ARM = "linked_registration_reason"
_ANTICIPATION_ARM = "unverified_adjacent_anticipation"
_BOUND_TOPIC_ARM = "topic_bound_to_relation"
_PARAPHRASED_OBJECT_ARM = "topic_bound_to_registration_paraphrase"
_TOPIC_MARKERS = ("about", "concerning", "regarding")
_TOPIC = re.compile(r"\b(?:about|concerning|regarding)\s+([^?!.;]+)", re.IGNORECASE)
_REASON_QUESTION = re.compile(r"^\s*(?:why\b|what\s+(?:was|is)\s+the\s+reason\b)", re.IGNORECASE)
_REASON_CUE = re.compile(r"\b(?:because|so\s+that|in\s+order\s+to)\s+([^?!.;]+)", re.IGNORECASE)


_REGISTRATION_OBJECT = (
    r"for\s+(?:a|an|the)\s+(?P<object>workshop|class|course|seminar)\s+"
    r"(?:about|concerning|regarding)\s+(?P<topic>[^.!?,;:\"“”]+?)"
)
_WHY_REGISTRATION = re.compile(
    r"why\s+did\s+(?P<speaker>[a-z][a-z -]*?)\s+(?:register|enroll|sign up)\b", re.IGNORECASE,
)
_CAUSAL_REGISTRATION = re.compile(
    r"what\s+(?:prompted|motivated|led)\s+(?P<speaker>[a-z][a-z -]*?)\s+to\s+"
    r"(?:register|enroll|sign up)\b", re.IGNORECASE,
)
_DATE_SURFACE = r"(?:\d{4}-\d{2}-\d{2}|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)"
_EVENT_DATE = r"(?:on\s+(?P<event_date>" + _DATE_SURFACE + r")\s+)?"
_TEMPORAL_SCOPE = re.compile(r"\s+(?:on|at|before|after|during|by|until|today|yesterday|last|next)\b", re.IGNORECASE)
_TRAILING_DATE = re.compile(r"\s+on\s+" + _DATE_SURFACE + r"$", re.IGNORECASE)
_REGISTRATION_SCOPE = re.compile(r"\s+" + _EVENT_DATE + _REGISTRATION_OBJECT + r"\?", re.IGNORECASE)
_COMPANION_NAME = r"(?-i:[A-Z][a-z]+(?:[ -][A-Z][a-z]+){0,2})"
_TOPIC_COMPANION = re.compile(
    r"\s+with\s+(?P<companion>" + _COMPANION_NAME + r"|pets)$", re.IGNORECASE,
)
_EVENT = (
    r"I\s+(?P<registration_verb>registered|enrolled|signed up)\s+" + _EVENT_DATE
    + r"(?:(?:(?P<joint>together\s+with|alongside)|with)\s+"
    r"(?P<companion>" + _COMPANION_NAME + r"|(?:my\s+)?pets)\s+)?"
    + _REGISTRATION_OBJECT
)
_REGISTRATION = re.compile(_EVENT + r"\.", re.IGNORECASE)
_INLINE_PURPOSE = re.compile(
    _EVENT + r"\s+(?:because\s+I|so\s+that\s+I|in\s+order\s+to)\s+"
    r"(?P<motive>[^.!?,;:\"“”]+)[.!]", re.IGNORECASE,
)
_LINKED_PURPOSE = re.compile(
    r"(?:That\s+(?:is|was)\s+because\s+I|I\s+did\s+so\s+to|"
    r"By\s+doing\s+so,\s+I\s+hoped?\s+to)\s+(?P<motive>[^.!?,;:\"“”]+)[.!]",
    re.IGNORECASE,
)
_ANTICIPATION = r"(?:I\s+)?can(?:not|['’]t)\s+wait\s+to\s+(?P<motive>[^.!?,;:\"“”]+?)"
_BARE_ANTICIPATION = re.compile(_ANTICIPATION + r"[.!]", re.IGNORECASE)
_EXPLICIT_ANTICIPATION = re.compile(
    _ANTICIPATION + r",\s+(?:which|and that)\s+is\s+why\s+I\s+(?:signed up|registered|enrolled)[.!]",
    re.IGNORECASE,
)
_TOPIC_BOUNDARY = re.compile(
    r"\b(?:and|or|but|because|when|while|after|before|on|at|during)\b", re.IGNORECASE,
)
_MOTIVE_CONTRAST = re.compile(r"\b(?:but|however|although)\b", re.IGNORECASE)
_QUOTES = ('"', '“', '”')


def _canonical(text: str) -> str:
    return " ".join(text.casefold().split())


def _topic_and_companion(text):
    text = text.strip()
    match = _TOPIC_COMPANION.search(text)
    if match:
        return _canonical(text[:match.start()]), _canonical(match["companion"])
    return _canonical(text), ""


def _next_phrase_in_turn(phrases, index):
    following = index + 1
    if following < len(phrases) and phrases[following]["turno"] == phrases[index]["turno"]:
        return phrases[following]["texto"]
    return ""


def _registration_date(text):
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _registration_reason(question, sessions, turns, tokenize, normalize):
    """Return the proof check and whether multiple event mentions fit the request."""
    question = question.strip()
    causal = _CAUSAL_REGISTRATION.match(question)
    head = causal or _WHY_REGISTRATION.match(question)
    if not head:
        return None, False
    asked = _REGISTRATION_SCOPE.fullmatch(question, head.end())
    if not asked:
        # Requests with a recognized causal paraphrase or temporal
        # qualifier still need proof when their scope cannot be parsed.
        if causal or _TEMPORAL_SCOPE.match(question, head.end()):
            return lambda _: None, False
        return None, False
    asked_date = _registration_date(asked["event_date"])
    if asked["event_date"] and not asked_date:
        return lambda _: None, False
    subject = _canonical(head["speaker"])
    topic, companion = _topic_and_companion(asked["topic"])
    activity = asked["object"].casefold()
    candidates = []
    if normalize(topic) and not _TOPIC_BOUNDARY.search(topic):
        # Count events before looking for a motive. A partially supported
        # event can still be the referent intended by the question.
        for si, phrases in enumerate(sessions):
            for pi, event in enumerate(phrases):
                turn = turns[si][event["turno"]]
                if _canonical(turn["speaker"]) != subject or any(mark in turn["text"] for mark in _QUOTES):
                    continue
                stated = _INLINE_PURPOSE.fullmatch(event["texto"]) or _REGISTRATION.fullmatch(event["texto"])
                if not stated or stated["object"].casefold() != activity:
                    continue
                stated_date = _registration_date(stated["event_date"])
                if asked_date and stated_date and stated_date != asked_date:
                    continue
                stated_companion = _canonical(stated["companion"]).removeprefix("my ") if stated["joint"] else ""
                if companion and stated_companion and stated_companion != companion:
                    continue
                # A trailing name can identify the topic rather than a
                # participant. Use the topic for ambiguity, not the role.
                raw_topic = _TRAILING_DATE.sub("", stated["topic"]) if asked_date else stated["topic"]
                if companion:
                    stated_topic, _ = _topic_and_companion(raw_topic)
                else:
                    stated_topic = _canonical(raw_topic)
                if stated_topic == topic:
                    candidates.append((si, pi, stated, turn["speaker"], stated_companion, stated_date))

    def has_motive(text):
        return len(normalize(text)) >= 2 and not _MOTIVE_CONTRAST.search(text)

    def reason_phrase(triple):
        if len(candidates) != 1:
            return None
        si, pi, stated, speaker, stated_companion, stated_date = candidates[0]
        if (companion and stated_companion != companion) or (asked_date and stated_date != asked_date):
            return None
        if ((triple["session"], triple["phrase"]) != (si, pi)
                or triple["s"] != tokenize(speaker) or triple["polarity"] != "affirmative"):
            return None
        if stated.re is _INLINE_PURPOSE:
            return pi if has_motive(stated["motive"]) else None
        following = _next_phrase_in_turn(sessions[si], pi)
        link = _LINKED_PURPOSE.fullmatch(following) or _EXPLICIT_ANTICIPATION.fullmatch(following)
        if link and has_motive(link["motive"]):
            return pi + 1
        return None

    return reason_phrase, len(candidates) > 1


def _include_reason_witness(result, sessions, reason_phrase):
    witness = result["witness"]
    if not witness:
        return None
    pi = reason_phrase(witness["triple"])
    if pi is None or pi == witness["phrase"]:
        return None
    si = witness["session"]
    if not any((item["session_index"], item["phrase"]) == (si, pi) for item in result["items"]):
        result["items"].append({"session_index": si, "phrase": pi, "text": sessions[si][pi]["texto"]})
        result["items"].sort(key=lambda item: (item["session_index"], item["phrase"]))
    return pi


def _topic(text: str, normalize) -> tuple[str, ...]:
    match = _TOPIC.search(text)
    return normalize(match[1]) if match else ()


def _contains_topic(phrase: str, topic: tuple[str, ...], normalize) -> bool:
    for match in _TOPIC.finditer(phrase):
        terms = normalize(match[1])
        if any(terms[i:i + len(topic)] == topic for i in range(len(terms) - len(topic) + 1)):
            return True
    return False


def _occurrences(terms, subsequence):
    width = len(subsequence)
    return sum(terms[i:i + width] == subsequence for i in range(len(terms) - width + 1))


_REGISTRATION_OBJECT_EQUIVALENTS = {"course": "class", "class": "course"}
_REGISTRATION_HEADS = {"signed up": "sign", "registered": "register", "enrolled": "enroll"}


def _registration_object_variant(role, paraphrases):
    alternate = _REGISTRATION_OBJECT_EQUIVALENTS.get(_canonical(role))
    if alternate and any(_canonical(proposal) == alternate for proposal in paraphrases.get(role, [])):
        return alternate
    return None


def _topic_on_object(request, triple, phrase, topic, normalize, *, paraphrases=None):
    """Require topic tokens inside the matched relation and its original phrase."""
    if triple.get("alias_applied") or (triple.get("pronoun_replaced") or {}).get("side") == "o":
        return False
    object_terms = normalize(" ".join(triple["o"]))
    if triple["pattern"] == "PREP" and triple["p"].partition(" ")[2] in _TOPIC_MARKERS:
        return object_terms[:len(topic)] == topic and _contains_topic(phrase, topic, normalize)

    raw_terms = normalize(phrase)
    registration = (_INLINE_PURPOSE.fullmatch(phrase) or _REGISTRATION.fullmatch(phrase)) if paraphrases else None
    for role in request.get("relation", request).get("O", []):
        literal = normalize(role)
        if not literal:
            continue
        anchors = (literal,)
        if registration and triple["p"].split()[0] == _REGISTRATION_HEADS[_canonical(registration["registration_verb"])]:
            alternate = _registration_object_variant(role, paraphrases)
            if alternate and registration["object"].casefold() in (_canonical(role), alternate):
                anchors += (normalize(alternate),)
        if sum(_occurrences(object_terms, anchor) for anchor in anchors) != 1:
            continue
        for anchor in anchors:
            for marker in _TOPIC_MARKERS:
                qualified = anchor + normalize(marker) + topic
                if _occurrences(object_terms, qualified) and _occurrences(raw_terms, qualified):
                    return True
    return False


def _anticipation_control(sessions, turns, topic, tokenize, normalize):
    """Ablation only: allow bare anticipation beside a matched event."""
    def reason_phrase(triple):
        si, pi = triple["session"], triple["phrase"]
        phrases = sessions[si]
        event = phrases[pi]
        text = event["texto"]
        if topic and not _contains_topic(text, topic, normalize):
            return None
        if any(len(normalize(cue[1])) >= 2 for cue in _REASON_CUE.finditer(text)):
            return pi
        turn = turns[si][event["turno"]]
        if (triple["s"] != tokenize(turn["speaker"]) or triple["polarity"] != "affirmative"
                or any(mark in turn["text"] for mark in _QUOTES)):
            return None
        motive = _BARE_ANTICIPATION.fullmatch(_next_phrase_in_turn(phrases, pi))
        if motive and len(normalize(motive["motive"])) >= 2:
            return pi + 1
        return None

    return reason_phrase


def _match_with_constraints(
    original, sessions, topic, reason_required, normalize, *,
    reason_phrase=None, object_topic=False, object_paraphrase=False,
):
    def match(request, triple, paraphrases, *, ablate=None):
        result = original(request, triple, paraphrases, ablate=ablate)
        if not result["matched"]:
            return result
        if reason_phrase is not None:
            if reason_phrase(triple) is None:
                return {**result, "matched": False, "reason": "registration_reason_missing"}
            return result
        phrase = sessions[triple["session"]][triple["phrase"]]["texto"]
        if topic:
            if object_topic:
                topic_supported = _topic_on_object(
                    request, triple, phrase, topic, normalize,
                    paraphrases=paraphrases if object_paraphrase else None,
                )
            else:
                topic_supported = _contains_topic(phrase, topic, normalize)
            if not topic_supported:
                return {**result, "matched": False, "reason": "question_topic_missing"}
        if reason_required and not any(len(normalize(cue[1])) >= 2 for cue in _REASON_CUE.finditer(phrase)):
            return {**result, "matched": False, "reason": "explicit_reason_missing"}
        return result

    return match


def _record_result(result: dict, sessions: list, turns: list) -> dict:
    witness = result["witness"]
    return {
        "reason": result["reason"],
        "witness_session": witness["session"] if witness else None,
        "items": [
            (item["session_index"], turns[item["session_index"]][
                sessions[item["session_index"]][item["phrase"]]["turno"]
            ]["dia_id"])
            for item in result["items"]
        ],
    }


def _score(rows: dict, labels: dict) -> dict:
    counts = Counter(emissions_unanswerable=0, answerable_abstentions=0, witness_session_hits=0,
                     labelled_turn_hits=0, answerable_emitted_items=0, items_in_labelled_sessions=0)
    for key, row in rows.items():
        label = labels[key]
        if not label["answerable"]:
            counts["emissions_unanswerable"] += bool(row["items"])
            continue
        turns = set(label["evidence"])
        sessions = {int(match[1]) - 1 for turn in turns if (match := re.match(r"D(\d+):", turn))}
        counts["answerable_abstentions"] += not row["items"]
        counts["witness_session_hits"] += row["witness_session"] in sessions
        counts["labelled_turn_hits"] += any(turn in turns for _, turn in row["items"])
        counts["answerable_emitted_items"] += len(row["items"])
        counts["items_in_labelled_sessions"] += sum(session in sessions for session, _ in row["items"])
    return dict(counts)


def _labelled_turn_hits(rows: dict, labels: dict) -> set[str]:
    return {key for key, row in rows.items() if labels[key]["answerable"]
            and any(turn in labels[key]["evidence"] for _, turn in row["items"])}


def evaluate(lab: Path, dataset: Path, *, question_constraints: bool = False) -> dict:
    for name, expected in _FILES.items():
        if hashlib.sha256((lab / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"frozen input changed: {name}")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(lab.resolve()))
    import compreensao_common as common

    common.stem = lru_cache(maxsize=16384)(common.stem)
    import triple_extractor as extractor

    extractor.verb_base = lru_cache(maxsize=16384)(extractor.verb_base)
    extractor.head_verb = lru_cache(maxsize=16384)(extractor.head_verb)
    import assembly
    import compreensao_worker as worker

    manifest = {
        row["key"]: row for row in json.loads((lab / "teto-manifesto.json").read_bytes())["questions"]
        if row["dataset"] == "locomo"
    }
    requests = jsonl((lab / "compreensao_requests.jsonl").read_bytes(), "question_key")
    frozen = jsonl((lab / "run-compreensao-fix.jsonl").read_bytes(), "question_key")
    keys_by_sample: dict[str, list[str]] = {}
    for key in manifest:
        keys_by_sample.setdefault(key.partition("::")[0], []).append(key)
    constraint_arms = _CONSTRAINT_ARMS + (
        _LINKED_REASON_ARM, _ANTICIPATION_ARM, _BOUND_TOPIC_ARM, _PARAPHRASED_OBJECT_ARM,
    )
    arms = _ARMS + constraint_arms if question_constraints else _ARMS
    outputs: dict[str, dict] = {arm: {} for arm in arms}
    labels = {}
    data_hashes = {}
    original_coreference = worker.resolve_pronouns_in_triples
    original_match = assembly.match_triple
    constraint_counts = Counter(topic=0, reason=0, both=0, registration_reason=0,
                                ambiguous_registration=0, causal_registration=0, companion_registration=0,
                                temporal_registration=0, topical_registration_paraphrase=0)
    linked_witnesses = Counter()

    @lru_cache(maxsize=32768)
    def normalize(text: str) -> tuple[str, ...]:
        return tuple(common.stem(token) for token in common.tokenize(text) if token not in common.STOPWORDS)

    for sample, keys in sorted(keys_by_sample.items()):
        data = (dataset / "locomo" / "conversations" / f"{sample}.json").read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if any(digest != manifest[key]["question_file_sha256"] for key in keys):
            raise ValueError("conversation does not match the frozen manifest")
        data_hashes[sample] = digest
        record = json.loads(data)
        conversation = record["conversation"]
        sessions = worker.load_locomo_sessions(record)
        turns = [conversation[f"session_{i + 1}"] for i in range(len(sessions))]
        label_by_key = {f"{sample}::{row['question']}": row for row in record["qa"]}
        if set(label_by_key) != set(keys):
            raise ValueError("conversation questions do not match the frozen manifest")
        cache_keys = [(sample, i) for i in range(len(sessions))]
        a, b = conversation["speaker_a"], conversation["speaker_b"]
        token_maps = {
            "source_speaker": {a: common.tokenize(a), b: common.tokenize(b)},
            "swapped_speaker": {a: common.tokenize(b), b: common.tokenize(a)},
        }
        if question_constraints:
            for arm in constraint_arms:
                token_maps[arm] = token_maps["source_speaker"]
            constraints = {
                key: (_topic(manifest[key]["question_text"], normalize),
                      bool(_REASON_QUESTION.match(manifest[key]["question_text"])))
                for key in keys
            }
            registration_checks = {
                key: _registration_reason(manifest[key]["question_text"], sessions, turns,
                                          common.tokenize, normalize)
                for key in keys
            }
            for key, (check, ambiguous) in registration_checks.items():
                constraint_counts["registration_reason"] += check is not None
                constraint_counts["ambiguous_registration"] += ambiguous
                if check is not None:
                    question = manifest[key]["question_text"].strip()
                    constraint_counts["companion_registration"] += bool(
                        _TOPIC_COMPANION.search(question.removesuffix("?").rstrip())
                    )
                    head = _WHY_REGISTRATION.match(question) or _CAUSAL_REGISTRATION.match(question)
                    constraint_counts["temporal_registration"] += bool(
                        head and _TEMPORAL_SCOPE.match(question, head.end())
                    )
            constraint_counts["causal_registration"] += sum(
                bool(_CAUSAL_REGISTRATION.match(manifest[key]["question_text"].strip())) for key in keys
            )
            for key, (topic, reason) in constraints.items():
                constraint_counts["topic"] += bool(topic)
                constraint_counts["reason"] += reason
                constraint_counts["both"] += bool(topic) and reason
                request = requests[key]["request"]
                if topic and request and common.validate_request(request)[0]:
                    constraint_counts["topical_registration_paraphrase"] += any(
                        _registration_object_variant(role, request.get("paraphrases") or {})
                        for role in request["relation"].get("O", [])
                    )

        def bind(triples: list, links: list) -> list:
            bound = []
            for triple in original_coreference(triples, links):
                turn = turns[triple["session"]][triple["turn"]]
                tokens = names.get(turn["speaker"])
                if tokens and not any(mark in turn["text"] for mark in _QUOTES):
                    triple = _bind_speaker(triple, tokens)
                bound.append(triple)
            return bound

        for arm in arms:
            names = token_maps.get(arm, {})
            resolver = bind if names else original_coreference
            with patch.object(worker, "resolve_pronouns_in_triples", resolver):
                for key in sorted(keys):
                    row = requests[key]
                    guard = nullcontext()
                    reason_phrase = None
                    if arm == _LINKED_REASON_ARM:
                        reason_phrase, _ = registration_checks[key]
                        if reason_phrase is None:
                            outputs[arm][key] = outputs["keep_topic_and_reason"][key]
                            continue
                    if arm in constraint_arms:
                        raw_topic, raw_reason = constraints[key]
                        topic = raw_topic if arm != "require_reason" else ()
                        require_reason = raw_reason and arm != "keep_topic"
                        if arm in (_BOUND_TOPIC_ARM, _PARAPHRASED_OBJECT_ARM) and not topic:
                            outputs[arm][key] = outputs["keep_topic_and_reason"][key]
                            continue
                        if arm == _ANTICIPATION_ARM:
                            if not require_reason:
                                outputs[arm][key] = outputs["keep_topic_and_reason"][key]
                                continue
                            reason_phrase = _anticipation_control(sessions, turns, topic, common.tokenize, normalize)
                        if not topic and not require_reason and reason_phrase is None:
                            outputs[arm][key] = outputs["source_speaker"][key]
                            continue
                        matcher = _match_with_constraints(
                            original_match, sessions, topic, require_reason, normalize,
                            reason_phrase=reason_phrase, object_topic=arm in (_BOUND_TOPIC_ARM, _PARAPHRASED_OBJECT_ARM),
                            object_paraphrase=arm == _PARAPHRASED_OBJECT_ARM,
                        )
                        guard = patch.object(assembly, "match_triple", matcher)
                    with guard:
                        result = worker.verify_question(
                            manifest[key]["question_text"], sessions, row["request"],
                            coref_by_session=row.get("coref_by_session"), cache_keys=cache_keys,
                        )
                    reason_index = _include_reason_witness(result, sessions, reason_phrase) if reason_phrase else None
                    recorded = _record_result(result, sessions, turns)
                    if reason_index is not None:
                        recorded["adjacent_reason_phrase"] = reason_index
                        linked_witnesses[arm] += 1
                    outputs[arm][key] = recorded

        for key, label in label_by_key.items():
            answerable = label["category"] != 5
            if answerable != manifest[key]["answerable"]:
                raise ValueError("label answerability disagrees with the manifest")
            labels[key] = {"answerable": answerable, "evidence": label.get("evidence", [])}

    baseline = outputs["baseline"]
    if len(labels) != 357 or sum(label["answerable"] for label in labels.values()) != 275:
        raise ValueError("incorrect LoCoMo pilot coverage")
    if any(frozen[key]["abstained"] == bool(row["items"]) or frozen[key]["reason"] != row["reason"]
           for key, row in baseline.items()):
        raise ValueError("baseline does not reproduce frozen LoCoMo abstentions and reasons")
    results = {}
    for arm, output in outputs.items():
        digest = hashlib.sha256(json.dumps(output, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        results[arm] = {
            **_score(output, labels),
            "gained_emissions": sum(bool(row["items"]) and not baseline[key]["items"] for key, row in output.items()),
            "lost_emissions": sum(not row["items"] and bool(baseline[key]["items"]) for key, row in output.items()),
            "selected_evidence_sha256": digest,
        }
    report = {"questions": 357, "answerable": 275, "unanswerable": 82,
              "nltk_version": version("nltk"), "dataset_sha256": data_hashes, "arms": results}
    if question_constraints:
        report["question_constraint_coverage"] = dict(constraint_counts)
        for arm in (_LINKED_REASON_ARM, _ANTICIPATION_ARM):
            results[arm]["adjacent_reason_witnesses"] = linked_witnesses[arm]
        control = outputs["source_speaker"]
        control_hits = _labelled_turn_hits(control, labels)
        for arm in constraint_arms:
            arm_hits = _labelled_turn_hits(outputs[arm], labels)
            results[arm]["retained_source_speaker_turn_hits"] = len(control_hits & arm_hits)
            results[arm]["new_labelled_turn_hits"] = len(arm_hits - control_hits)
            results[arm]["blocked_source_speaker_unanswerable_emissions"] = sum(
                not labels[key]["answerable"] and bool(row["items"]) and not outputs[arm][key]["items"]
                for key, row in control.items()
            )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-directory", required=True, type=Path)
    parser.add_argument("--dataset-directory", required=True, type=Path)
    parser.add_argument("--question-constraints", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.lab_directory, args.dataset_directory,
                              question_constraints=args.question_constraints), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
