"""The frame itself, without a mouse, OCR or network. Needs an X display."""
import os
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="needs an X display")
np = pytest.importorskip("numpy")
pytest.importorskip("PIL")

import frame_logic as fl  # noqa: E402
import frame_window as fw  # noqa: E402
from engines import Translation  # noqa: E402
from frame_logic import Rect  # noqa: E402

CONFIG = {"engine": "deepl", "my_language": "tr", "second_language": "en"}


@pytest.fixture
def world(monkeypatch):
    """A fake screen, reader and translator; `sent` lists what was translated."""
    w = SimpleNamespace(picture=np.full((100, 400), 255, np.uint8), text="Hello world",
                        confidence=95.0, config=dict(CONFIG), sent=[], closed=0)

    def translate(text, config):
        w.sent.append(text)
        return Translation(f"<{text}>", "en", config["my_language"])

    monkeypatch.setattr(fw, "grab", lambda rect: w.picture)
    monkeypatch.setattr(fw, "installed_languages", lambda: {"eng"})
    monkeypatch.setattr(fw, "read_picture", lambda _picture, _langs: (w.text, w.confidence))
    monkeypatch.setattr(fw, "translate_auto", translate)
    monkeypatch.setattr(fw, "load_config", lambda: w.config)
    monkeypatch.setattr(fw.Frame, "run_in_background", lambda self, work, *args: work(*args))
    monkeypatch.setattr(fw.GLib, "idle_add", lambda call, *args: call(*args))
    monkeypatch.setattr(fw.GLib, "timeout_add", lambda *_: 0)
    monkeypatch.setattr(fw, "monitors", lambda: [Rect(0, 0, 1920, 1080)])

    def on_close():
        w.closed += 1
    w.frame = fw.Frame(Rect(300, 300, 400, 100), on_close)
    yield w
    w.frame.close()


def looks(frame, n=3):
    for _ in range(n):
        frame.tick()


def event(frame, dx, dy):
    """A mouse event at (dx, dy) from the inside's top-left corner."""
    return SimpleNamespace(button=1, type=fw.Gdk.EventType.BUTTON_PRESS,
                           x_root=frame.rect.x + dx, y_root=frame.rect.y + dy)


def drag(frame, start, by):
    frame.on_press(None, event(frame, *start))
    begin = event(frame, *start)
    frame.on_motion(None, SimpleNamespace(x_root=begin.x_root + by[0], y_root=begin.y_root + by[1]))
    frame.on_release(None, None)


def press_button(frame, button_x):
    frame.on_press(None, event(frame, fl.TAB_X + button_x + 5, -fl.BAND - 10))
    frame.on_release(None, None)


def test_translates_once_when_still(world):
    looks(world.frame, 2)
    assert world.sent == []
    looks(world.frame, 6)
    assert world.sent == ["Hello world"]
    assert world.frame.panel.get_text() == "<Hello world>"
    assert world.frame.direction == "EN → TR"


def test_corner_resizes_only_while_unlocked(world):
    f = world.frame
    drag(f, (401, 101), (50, 30))
    assert f.rect == (300, 300, 450, 130)
    press_button(f, fl.LOCK_X)
    assert f.locked
    drag(f, (451, 131), (50, 30))
    assert f.rect == (350, 330, 450, 130)         # locked: the band moves it instead
    press_button(f, fl.LOCK_X)
    assert not f.locked


def test_tab_moves_and_moving_hides_the_translation(world):
    f = world.frame
    looks(f)
    assert f.panel.get_visible()
    drag(f, (fl.TAB_X + 10, -fl.BAND - 10), (40, 0))
    assert f.rect == (340, 300, 400, 100)
    assert not f.panel.get_visible()


def test_nothing_is_read_while_dragging(world):
    f = world.frame
    f.on_press(None, event(f, fl.TAB_X + 10, -fl.BAND - 10))
    looks(f, 6)
    assert world.sent == []


def test_switch_pauses(world):
    f = world.frame
    looks(f)
    press_button(f, fl.SWITCH_X)
    assert not f.panel.get_visible()
    world.text = "Something new"
    looks(f, 6)
    assert world.sent == ["Hello world"]
    press_button(f, fl.SWITCH_X)
    looks(f)
    assert world.sent == ["Hello world", "Something new"]


def test_close_button(world):
    press_button(world.frame, fl.CLOSE_X)
    assert world.closed == 1


def test_late_answer_after_moving_is_dropped(world):
    f = world.frame
    old = f.request
    f.moved()
    f.on_answer(old, "late", "EN → TR")
    assert not f.panel.get_visible()


def test_answer_after_closing_is_dropped(world):
    f = world.frame
    old = f.request
    f.close()
    f.on_answer(old, "late", "EN → TR")
    assert f.tick() is False                      # the timer stops too


def test_moved_while_reading_sends_nothing(world, monkeypatch):
    def slow(_picture, _langs):
        world.frame.moved()
        return "Hello world", 95.0
    monkeypatch.setattr(fw, "read_picture", slow)
    looks(world.frame)
    assert world.sent == []


def test_same_text_is_not_sent_again(world):
    looks(world.frame)
    drag(world.frame, (fl.TAB_X + 10, -fl.BAND - 10), (3, 0))
    looks(world.frame)
    assert world.sent == ["Hello world"]
    assert world.frame.panel.get_text() == "<Hello world>"


def test_changed_language_is_not_reused(world):
    looks(world.frame)
    world.config["my_language"] = "de"
    world.frame.moved()
    looks(world.frame)
    assert world.sent == ["Hello world"] * 2
    assert world.frame.direction == "EN → DE"


@pytest.mark.parametrize("text, confidence, message", [
    ("Hello world", 40.0, "Couldn't read this clearly."),
    ("", 0.0, "No text found in the frame."),
    ("12 34", 95.0, "No text found in the frame."),
    ("word " * 1200, 95.0, "Too much text in the frame. Make it smaller."),
])
def test_unusable_text_is_not_sent(world, text, confidence, message):
    world.text, world.confidence = text, confidence
    looks(world.frame, 6)
    assert world.sent == []
    assert world.frame.panel.get_text() == message


def test_too_much_text_is_not_sent(world):
    world.text = "a" * 5001
    looks(world.frame)
    assert world.sent == []


def test_errors_are_shown_and_can_be_retried(world, monkeypatch):
    def fail(*_):
        raise fw.TranslateError("no connection")
    good = fw.translate_auto
    monkeypatch.setattr(fw, "translate_auto", fail)
    looks(world.frame)
    assert "no connection" in world.frame.panel.get_text()
    monkeypatch.setattr(fw, "translate_auto", good)
    world.frame.moved()
    looks(world.frame)
    assert world.frame.panel.get_text() == "<Hello world>"


def test_fallback_notice_is_shown(world, monkeypatch):
    monkeypatch.setattr(fw, "translate_auto", lambda *_: Translation(
        "Merhaba", "en", "tr", "google", "DeepL limit reached"))
    looks(world.frame)
    assert "Merhaba" in world.frame.panel.get_text()
    assert "Google · DeepL limit reached" in world.frame.panel.get_text()


def test_panel_over_tall_frame_does_not_restart(world):
    f = world.frame
    f.rect = Rect(5, 29, 1900, 1040)              # no room above or below
    world.picture = np.full((1040, 1900), 255, np.uint8)
    looks(f)
    hole = f.panel_hole()
    assert hole is not None
    covered = world.picture.copy()
    covered[hole.y: hole.y + hole.h, hole.x: hole.x + hole.w] = 0
    world.picture = covered                       # what a screenshot now shows
    looks(f, 4)
    assert f.panel.get_visible()
    assert world.sent == ["Hello world"]


def test_suspend_hides_and_resume_brings_back(world):
    f = world.frame
    looks(f)
    f.suspend()
    looks(f, 6)
    assert not f.win.get_visible() and not f.panel.get_visible()
    f.resume()
    assert f.win.get_visible()
    looks(f)
    assert f.panel.get_visible()


def test_tick_survives_errors(world, monkeypatch):
    def boom(_rect):
        raise RuntimeError("X hiccup")
    monkeypatch.setattr(fw, "grab", boom)
    assert world.frame.tick() is True
