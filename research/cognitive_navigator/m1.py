"""M1: canonical textual entry and immutable evidence view; no LLM or write tools."""
from copy import deepcopy
import hashlib
import json
from time import monotonic
from memoria_resolutiva.structural_text_recall import structural_text_symbol, TEXT_ADAPTER_FORMAT
from memoria_resolutiva.textual import tokenize
from .navigator import Navigator, NavigationLimit


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class TextNavigator(Navigator):
    """Host supplies already loaded observations from the same authorized snapshot."""
    def __init__(self, index, *, hierarchy_id, observations=(), **kwargs):
        super().__init__(index, hierarchy_id=hierarchy_id, **kwargs)
        allowed = {t.observation_id for t in self._rows.values() if t.observation_id}
        self._evidence = {}
        for envelope in observations:
            oid = envelope.get("observation_id")
            if oid in allowed and envelope.get("provenance", {}).get("hierarchy_id") == hierarchy_id:
                if oid in self._evidence and self._evidence[oid] != envelope:
                    raise ValueError("conflicting observation identity")
                self._evidence[oid] = deepcopy(envelope)

    def locate_text(self, fragment):
        if not isinstance(fragment, str) or not 0 < len(fragment.encode("utf-8")) <= 1024:
            self._charge("locate_text")
            raise ValueError("invalid text fragment")
        tokens = tokenize(fragment)
        addresses = [structural_text_symbol(t) for t in tokens]
        if not addresses or len(addresses) > self._max_depth:
            self._charge("locate_text")
            raise ValueError("invalid fragment token count")
        return {"query_addresses": addresses, **self.locate(addresses)}

    def witnesses(self, trajectory_id):
        self._charge("witnesses")
        row = self._occurrence(trajectory_id)
        envelope = self._evidence.get(row.observation_id)
        if envelope is None:
            return {"status": "unresolved", "reason": "observation unavailable"}
        event, prov = envelope["event"], envelope["provenance"]
        trail = tuple(a for i, a in enumerate(event["trail"])
                      if not i or a != event["trail"][i-1])
        if (event["source_id"] != row.source_id or event["sequence"] != row.sequence
                or trail != row.addresses or prov["hierarchy_id"] != self._hierarchy):
            return {"status": "unresolved", "reason": "occurrence mismatch"}
        text = prov.get("source_text")
        result = {"status": "observed", "trajectory_id": row.trajectory_id,
                  "observation_id": row.observation_id, "source_id": row.source_id,
                  "sequence": row.sequence, "addresses": list(row.addresses),
                  "source_kind": prov.get("source_kind"),
                  "evidence_kind": "stored_observation_not_truth"}
        if prov.get("adapter") == TEXT_ADAPTER_FORMAT:
            if not isinstance(text, str):
                return {"status": "unresolved", "reason": "missing source text"}
            data = text.encode("utf-8")
            if (hashlib.blake2b(data, digest_size=8).hexdigest() != event["signature"]
                    or len(data) != event["byte_length"]
                    or [structural_text_symbol(t) for t in tokenize(text)] != event["trail"]):
                return {"status": "unresolved", "reason": "text witness mismatch"}
            result.update(source_text=text, source_sha256=hashlib.sha256(data).hexdigest(),
                          source_text_is_untrusted=True)
        return result


def _wire(value):
    """64-bit opaque addresses must survive JavaScript JSON parsing exactly."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return str(value) if abs(value) > (2**53-1) else value
    if isinstance(value, dict):
        return {k: _wire(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_wire(v) for v in value]
    return value


def _address(value):
    if type(value) is int and 0 <= value <= 2**53-1:
        return value
    if isinstance(value, str) and 1 <= len(value) <= 20 and value.isascii() and value.isdecimal():
        out = int(value)
        if out <= 2**64-1 and str(out) == value:
            return out
    raise ValueError("invalid address; use decimal string for large IDs")


# name: (required args, optional args). No host-scope or write arguments.
TOOLS = {
    "locate_text": (("fragment",), ()),
    "locate": (("addresses",), ()),
    "inspect": (("trajectory_id",), ("offset",)),
    "neighbors": ((), ()),
    "follow": ((), ("direction",)),
    "backtrack": ((), ()),
    "branches": (("addresses",), ()),
    "resolve": (("addresses",), ()),
    "temporal": (("address", "operation"), ("anchor_revision_id",)),
    "witnesses": (("trajectory_id",), ()),
}


class Dispatcher:
    """In-process serialized boundary, not authentication or MCP transport."""
    tool_specs = TOOLS

    def __init__(self, navigator, *, max_calls=32, max_output_bytes=65536, max_seconds=30):
        if not (1 <= max_calls <= 256 and 256 <= max_output_bytes <= 1048576 and 0 < max_seconds <= 120):
            raise ValueError("invalid dispatcher limits")
        self._nav = navigator
        self._max_calls = max_calls
        self._remaining = max_output_bytes
        self._deadline = monotonic() + max_seconds
        self.audit = []

    def call(self, name, args):
        if len(self.audit) >= self._max_calls or self._remaining < 128 or monotonic() >= self._deadline:
            raise NavigationLimit("dispatcher budget exhausted")
        start = monotonic()
        status = "ok"
        request_digest = None
        try:
            if not isinstance(name, str) or name not in self.tool_specs or not isinstance(args, dict):
                raise ValueError("unsupported operation")
            required, optional = self.tool_specs[name]
            if not set(required) <= set(args) <= set(required + optional):
                raise ValueError("invalid arguments")
            raw = canonical_json(args).encode("utf-8")
            if len(raw) > 4096:
                raise ValueError("request too large")
            request_digest = hashlib.sha256(raw).hexdigest()
            values = dict(args)
            if "addresses" in values:
                if not isinstance(values["addresses"], list):
                    raise ValueError("addresses must be a list")
                values["addresses"] = [_address(a) for a in values["addresses"]]
            if "address" in values:
                values["address"] = _address(values["address"])
            result = _wire(getattr(self._nav, name)(**values))
            response = {"status": "ok", "data": result}
        except (ValueError, TypeError, KeyError, NavigationLimit):
            status = "rejected"
            response = {"status": status}
        encoded = canonical_json(response).encode("utf-8")
        if len(encoded) > self._remaining or monotonic() >= self._deadline:
            status = "bounded"
            response = {"status": status}
            encoded = canonical_json(response).encode("utf-8")
        self._remaining -= len(encoded)
        self.audit.append({"operation": name if isinstance(name, str) and name in self.tool_specs else "unknown",
                           "status": status, "request_sha256": request_digest,
                           "response_sha256": hashlib.sha256(encoded).hexdigest(),
                           "output_bytes": len(encoded), "elapsed_ms": (monotonic()-start)*1000})
        return response
