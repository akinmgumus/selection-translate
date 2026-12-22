"""The dimmed question and rectangle drawing. They need an X display."""
import os
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="needs an X display")

import chooser as ch  # noqa: E402
from chooser import Gdk  # noqa: E402


@pytest.fixture(autouse=True)
def no_real_grab(monkeypatch):
    # keep the tests from taking over the keyboard and mouse, or dimming the screen
    monkeypatch.setattr(ch.Dimmed, "_start", lambda self: None)


def key(name):
    return SimpleNamespace(keyval=getattr(Gdk, f"KEY_{name}"))


def click(x, y, button=1):
    return SimpleNamespace(button=button, x_root=x, y_root=y)


def ask(highlighted="selection", frame_missing=""):
    answers = []
    return ch.Chooser(answers.append, highlighted, frame_missing), answers


def test_enter_takes_the_highlighted_card():
    for method in ("selection", "frame"):
        c, answers = ask(method)
        c.on_key(None, key("Return"))
        assert answers == [method]


def test_arrows_move_the_highlight():
    c, answers = ask()
    c.on_key(None, key("Left"))            # already at the left end
    c.on_key(None, key("Right"))
    c.on_key(None, key("Return"))
    assert answers == ["frame"]


def test_esc_and_click_outside_cancel():
    c, answers = ask()
    c.on_key(None, key("Escape"))
    assert answers == [None]
    c, answers = ask()
    c.on_press(None, click(c.cards["selection"].x - 20, c.cards["selection"].y))
    assert answers == [None]


def test_click_on_a_card_chooses_it():
    c, answers = ask()
    card = c.cards["frame"]
    c.on_press(None, click(card.x + 5, card.y + 5))
    assert answers == ["frame"]


def test_unavailable_frame_cannot_be_chosen():
    c, answers = ask("frame", frame_missing="sudo apt install tesseract-ocr")
    card = c.cards["frame"]
    c.on_press(None, click(card.x + 5, card.y + 5))
    c.on_key(None, key("Right"))
    assert answers == []
    c.on_key(None, key("Return"))
    assert answers == ["selection"]        # the highlight never sat on the grey card


def test_answers_only_once():
    c, answers = ask()
    c.finish("frame")
    c.finish(None)
    assert answers == ["frame"]


def test_losing_the_keyboard_and_mouse_cancels():
    c, answers = ask()
    c.on_grab_broken()
    assert answers == [None]


def drag(picker, start, end):
    picker.on_press(None, click(*start))
    picker.on_motion(None, click(*end))
    picker.on_release(None, click(*end))


def test_drawing_works_in_any_direction():
    for start, end in (((100, 200), (500, 300)), ((500, 300), (100, 200))):
        answers = []
        drag(ch.AreaPicker(answers.append), start, end)
        assert answers == [(100, 200, 400, 100)]


def test_a_plain_click_does_not_draw():
    answers = []
    picker = ch.AreaPicker(answers.append)
    drag(picker, (100, 200), (103, 201))
    assert answers == []
    picker.on_key(None, key("Escape"))
    assert answers == [None]


def test_right_click_cancels_drawing():
    answers = []
    ch.AreaPicker(answers.append).on_press(None, click(100, 100, button=3))
    assert answers == [None]


def test_both_can_be_drawn():
    import cairo
    for window in (ask("frame")[0], ask(frame_missing="sudo apt install tesseract-ocr")[0],
                   ch.AreaPicker(lambda _a: None)):
        window.on_draw(None, cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1920, 1080)))
