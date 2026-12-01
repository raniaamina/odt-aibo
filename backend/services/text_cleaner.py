import ast
import json
from typing import Any

_WRAPPER_TYPES = {"text", "output", "message"}
_WRAPPER_KEYS = ("translation", "translated", "result", "content", "text", "value")


def clean_translation_text(val: Any) -> str:
    """Extract and sanitize pure text translation from any structured object or string representation.

    Handles models and APIs that return:
    - dict: {"type": "text", "content": "Cosine"} -> "Cosine"
    - stringified python dict: "{'type': 'text', 'content': 'Cosine'}" -> "Cosine"
    - stringified json: '{"type": "text", "content": "Cosine"}' -> "Cosine"
    - nested lists/blocks: [{"type": "text", "text": "Cosine"}] -> "Cosine"
    - markdown code fences: ```json\\n{"content": "Cosine"}\\n``` -> "Cosine"
    - plain string: "Cosine" -> "Cosine"

    Guarantees that mathematical sets (e.g. {x | x > 0}) and legitimate code/data
    are not inadvertently corrupted.
    """
    if val is None:
        return ""
    if isinstance(val, (int, float)):
        return str(val)

    if isinstance(val, dict):
        # 1. Type envelope check (e.g. {'type': 'text', 'content': '...'})
        if val.get("type") in _WRAPPER_TYPES:
            for k in ("content", "text", "value"):
                if k in val and val[k] is not None:
                    return clean_translation_text(val[k])

        # 2. Translation-specific keys
        for k in _WRAPPER_KEYS:
            if k in val and val[k] is not None:
                return clean_translation_text(val[k])

        # Fallback for unrecognized dict
        return str(val)

    if isinstance(val, list):
        if len(val) == 1:
            return clean_translation_text(val[0])
        items = [clean_translation_text(x) for x in val if x is not None]
        return " ".join(item for item in items if item)

    if isinstance(val, str):
        s = val.strip()

        # Strip markdown fences if the whole string is fenced
        if s.startswith("```"):
            lines = s.split("\n")
            if len(lines) >= 3 and lines[-1].strip() == "```":
                s = "\n".join(lines[1:-1]).strip()
            elif len(lines) >= 2 and lines[0].startswith("```"):
                s = "\n".join(lines[1:]).strip()

        # Check for dict wrapper in string (handles both JSON and Python literal dicts)
        if "{" in s and "}" in s:
            first_brace = s.find("{")
            last_brace = s.rfind("}")
            sub = s[first_brace:last_brace + 1]
            parsed = None
            try:
                parsed = json.loads(sub)
            except Exception:
                try:
                    parsed = ast.literal_eval(sub)
                except Exception:
                    parsed = None

            if isinstance(parsed, dict):
                has_wrapper = (
                    parsed.get("type") in _WRAPPER_TYPES
                    or any(k in parsed for k in _WRAPPER_KEYS)
                )
                if has_wrapper:
                    cleaned = clean_translation_text(parsed)
                    if cleaned:
                        return cleaned

        return s

    return str(val).strip()
