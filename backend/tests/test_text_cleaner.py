import pytest
from backend.services.text_cleaner import clean_translation_text
from backend.routers.translation import _parse_json_array


def test_clean_translation_dict_envelope():
    # Direct dict with type/content
    assert clean_translation_text({"type": "text", "content": "Cosine"}) == "Cosine"
    assert clean_translation_text({"type": "text", "text": "Cosine"}) == "Cosine"
    assert clean_translation_text({"type": "output", "value": "Cosine"}) == "Cosine"


def test_clean_translation_dict_keys():
    assert clean_translation_text({"translation": "Kosinus"}) == "Kosinus"
    assert clean_translation_text({"translated": "Kosinus"}) == "Kosinus"
    assert clean_translation_text({"result": "Kosinus"}) == "Kosinus"
    assert clean_translation_text({"content": "Bab 1, Memperkenalkan Writer"}) == "Bab 1, Memperkenalkan Writer"


def test_clean_translation_stringified_python_dict():
    # User's exact reported bug: "{'type': 'text', 'content': 'Cosine'}"
    raw = "{'type': 'text', 'content': 'Cosine'}"
    assert clean_translation_text(raw) == "Cosine"

    raw_single = "{'translation': 'Kosinus'}"
    assert clean_translation_text(raw_single) == "Kosinus"


def test_clean_translation_stringified_json():
    raw = '{"type": "text", "content": "Cosine"}'
    assert clean_translation_text(raw) == "Cosine"


def test_clean_translation_nested_blocks():
    nested = {"type": "text", "content": [{"type": "text", "text": "Cosine"}]}
    assert clean_translation_text(nested) == "Cosine"


def test_clean_translation_markdown_fences():
    fenced = "```json\n{\"type\": \"text\", \"content\": \"Cosine\"}\n```"
    assert clean_translation_text(fenced) == "Cosine"


def test_clean_translation_preserves_legitimate_content():
    # Plain text
    assert clean_translation_text("Cosine") == "Cosine"
    assert clean_translation_text("Bab 1. Pengenalan LibreOffice") == "Bab 1. Pengenalan LibreOffice"

    # Mathematical expressions with braces
    math_expr = "{x | x > 0}"
    assert clean_translation_text(math_expr) == "{x | x > 0}"

    # Code / config snippets that shouldn't be mangled
    config_snippet = '{"host": "localhost", "port": 8080}'
    assert clean_translation_text(config_snippet) == '{"host": "localhost", "port": 8080}'


def test_parse_json_array_unwraps_objects():
    # Raw JSON array of object dictionaries
    raw_json = '[{"type": "text", "content": "Cosine"}, {"type": "text", "content": "Sine"}]'
    result = _parse_json_array(raw_json, expected=2)
    assert result == ["Cosine", "Sine"]


def test_parse_json_array_mixed_types():
    raw_json = '[{"content": "Kosinus"}, "Sinus", {"translation": "Tangen"}]'
    result = _parse_json_array(raw_json, expected=3)
    assert result == ["Kosinus", "Sinus", "Tangen"]
