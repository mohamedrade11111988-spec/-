from app.bot import MAIN_MENU, markup


def test_main_menu_uses_compact_inline_keyboard():
    keyboard = markup()["inline_keyboard"]
    assert len(keyboard) == 5
    assert all(len(row) <= 2 for row in keyboard)
    assert keyboard[0][0]["callback_data"] == "m:grids"
    assert keyboard[-1][0]["callback_data"] == "m:stop"


def test_custom_keyboard_is_not_used():
    payload = markup()
    assert "keyboard" not in payload
    assert "inline_keyboard" in payload
