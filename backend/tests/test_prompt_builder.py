def test_build_system_prompt_includes_languages():
    from backend.services.prompt_builder import build_system_prompt
    out = build_system_prompt(
        source_lang="en", target_lang="id", tone="formal",
        global_rules="", project_rules="", glossary=[],
    )
    assert "en" in out
    assert "id" in out


def test_build_system_prompt_formal_and_casual_tone():
    from backend.services.prompt_builder import build_system_prompt
    formal = build_system_prompt("en", "id", "formal", "", "", [])
    casual = build_system_prompt("en", "id", "casual", "", "", [])
    assert "formal" in formal
    assert "santai" in casual


def test_build_system_prompt_includes_glossary():
    from backend.services.prompt_builder import build_system_prompt
    out = build_system_prompt(
        "en", "id", "formal", "", "",
        [{"source": "button", "target": "tombol"}],
    )
    assert "button" in out
    assert "tombol" in out


def test_build_system_prompt_preserves_formatting_rule():
    from backend.services.prompt_builder import build_system_prompt
    out = build_system_prompt("en", "id", "formal", "", "", [])
    assert "asterisk" in out.lower() or "simbol" in out.lower()


def test_build_user_message_plain():
    from backend.services.prompt_builder import build_user_message
    msg = build_user_message("Hello")
    assert "Hello" in msg


def test_build_user_message_batch():
    from backend.services.prompt_builder import build_batch_user_message
    msg = build_batch_user_message(["Hello", "World"])
    assert "Hello" in msg
    assert "World" in msg
