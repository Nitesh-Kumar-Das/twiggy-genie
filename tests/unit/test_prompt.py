from app.agent.prompt import SYSTEM_PROMPT


def test_replies_use_latin_letters_unless_the_user_does_not() -> None:
    style = " ".join(SYSTEM_PROMPT.split("Style:")[1].split())
    assert "always in Latin letters (a-z)" in style
    assert "unless the user's own message is in another script" in style
