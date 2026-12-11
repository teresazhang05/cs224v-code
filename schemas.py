"""JSON contracts for the small audit and correction runner."""


def _object(properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(items):
    return {"type": "array", "items": items}


_text = {"type": "string"}
_id = {"type": "string", "minLength": 1}
_texts = _array(_text)
_evidence = _object({"step_id": _id, "detail": _text})
_finding = _object({
    "id": _id,
    "requirement": _text,
    "description": _text,
    "evidence": _array(_evidence),
    "first_observed": {"type": ["string", "null"]},
    "later_development": _text,
    "status": {"enum": ["supported", "unresolved", "retracted"]},
    "alternatives": _texts,
})

SCHEMAS = {
    "trace": _object({
        "id": _id,
        "task": _text,
        "steps": _array(_object({"id": _id, "text": _text})),
        "final": _text,
    }),
    "review": _object({
        "findings": _array(_finding),
        "unexamined": _texts,
        "evidence_requests": _texts,
    }),
    "correction": _object({
        "finding_id": _id,
        "checkpoint": _id,
        "eligible": {"type": "boolean"},
        "kind": {"enum": ["information", "file_edit", "none"]},
        "change": _text,
        "evidence": _array(_id),
        "target_check": _text,
        "preservation_check": _text,
        "limitations": _texts,
    }),
    "check": _object({
        "decision": {"enum": ["approve", "revise", "decline"]},
        "reason": _text,
        "required_changes": _texts,
    }),
    "outcome": _object({
        "status": {"enum": ["completed", "failed", "incomplete"]},
        "target_pass": {"type": ["boolean", "null"]},
        "preservation_pass": {"type": ["boolean", "null"]},
        "final_score": {"type": ["number", "null"]},
        "evidence": _texts,
        "later_errors": _texts,
        "information_available": {"type": ["boolean", "null"]},
        "information_used": {"type": ["boolean", "null"]},
    }),
    "analysis": _object({
        "target_effect": _text,
        "persistence": _text,
        "overall_effect": _text,
        "limitations": _texts,
    }),
}

for _schema in SCHEMAS.values():
    _schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
