"""Which translation method is on. Needs an X display; chooser and frame are faked."""
import os
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="needs an X display")

import selection_translate as st  # noqa: E402


class FakeDimmed:
    def __init__(self, done, *args):
        self.done, self.args, self.finished = done, args, False

    def finish(self, answer):
        if not self.finished:
            self.finished = True
            self.done(answer)


class FakeFrame:
    def __init__(self, area, on_close):
        self.area, self.on_close, self.log = area, on_close, []

    def __getattr__(self, name):           # suspend / resume / close: just note them
        return lambda: self.log.append(name)


@pytest.fixture
def world(monkeypatch, tmp_path):
    w = SimpleNamespace(choosers=[], pickers=[], frames=[], notes=[])

    def maker(items, cls):
        def make(*args):
            items.append(cls(*args))
            return items[-1]
        return make
    monkeypatch.setattr(st, "Chooser", maker(w.choosers, FakeDimmed))
    monkeypatch.setattr(st, "AreaPicker", maker(w.pickers, FakeDimmed))
    monkeypatch.setattr(st, "make_frame", maker(w.frames, FakeFrame))
    monkeypatch.setattr(st, "missing_packages", lambda: [])
    monkeypatch.setattr(st, "notify", w.notes.append)
    monkeypatch.setattr(st, "MODE_PATH", tmp_path / "mode")
    w.app = st.App()
    yield w
    w.app.popup.destroy()


AREA = (100, 100, 400, 100)


def choose_frame(w, area=AREA):
    w.app.ask()
    w.choosers[-1].finish("frame")
    w.pickers[-1].finish(area)


def test_starts_with_mouse_selection_without_asking(world):
    assert world.app.mode == "selection" and world.choosers == []


def test_choosing_the_frame_turns_selection_off(world):
    choose_frame(world)
    assert world.app.mode == "frame"
    assert world.frames[0].area == AREA
    world.app._on_selection_changed(SimpleNamespace(get_owner=lambda: None), None)
    assert not world.app.pending


def test_choosing_selection_closes_the_frame(world):
    choose_frame(world)
    world.app.ask()
    world.choosers[-1].finish("selection")
    assert world.app.mode == "selection"
    assert world.frames[0].log[-1] == "close"
    assert world.app.frame is None


def test_cancel_keeps_everything_as_it_was(world):
    world.app.ask()
    world.choosers[-1].finish(None)
    assert world.app.mode == "selection"
    choose_frame(world)
    world.app.ask()
    world.choosers[-1].finish("frame")
    world.pickers[-1].finish(None)         # cancelled while drawing the new one
    assert world.app.mode == "frame"
    assert world.frames[0].log == ["suspend", "resume"]
    assert len(world.frames) == 1


def test_new_drawing_replaces_the_old_frame(world):
    choose_frame(world)
    choose_frame(world, (5, 5, 300, 60))
    assert world.frames[0].log[-1] == "close"
    assert world.app.frame is world.frames[1]


def test_off_closes_whatever_is_on(world):
    choose_frame(world)
    world.app.set_mode("off")
    assert world.app.mode == "off" and world.frames[0].log[-1] == "close"


def test_close_button_turns_translating_off(world):
    choose_frame(world)
    world.frames[0].on_close()
    assert world.app.mode == "off"
    assert world.notes[-1] == "Translate: OFF"


def test_second_ask_is_ignored(world):
    world.app.ask()
    world.app.ask()
    assert len(world.choosers) == 1
    world.choosers[0].finish("frame")
    world.app.ask()                        # now drawing
    assert len(world.choosers) == 1
    world.pickers[0].finish(None)
    world.app.ask()
    assert len(world.choosers) == 2


@pytest.mark.parametrize("drawing", [False, True])
def test_off_cancels_the_question(world, drawing):
    world.app.ask()
    if drawing:
        world.choosers[0].finish("frame")
    world.app.turn_off()
    assert (world.pickers if drawing else world.choosers)[0].finished
    assert world.app.mode == "off"
    world.app.ask()
    assert len(world.choosers) == 2        # can be asked again


def test_last_method_is_highlighted_next_time(world):
    world.app.ask()
    assert world.choosers[0].args[0] == "selection"
    world.choosers[0].finish("frame")
    world.pickers[0].finish(AREA)
    world.app.set_mode("off")
    world.app.ask()
    assert world.choosers[1].args[0] == "frame"


def test_damaged_mode_file_is_harmless(world):
    st.MODE_PATH.write_bytes(b"\xff\xfe nonsense")
    world.app.ask()
    assert world.choosers[0].args[0] == "selection"


def test_missing_packages_are_passed_on(world, monkeypatch):
    monkeypatch.setattr(st, "missing_packages", lambda: ["tesseract-ocr", "python3-pil"])
    world.app.ask()
    assert world.choosers[0].args[1] == "sudo apt install tesseract-ocr python3-pil"


def test_frame_that_cannot_open_falls_back(world, monkeypatch):
    def broken(*_):
        raise RuntimeError("no")
    monkeypatch.setattr(st, "make_frame", broken)
    choose_frame(world)
    assert world.app.mode == "off"
    assert "Reading Frame" in world.notes[-1]


def test_selection_mode_does_not_load_ocr_packages():
    import subprocess
    import sys
    from pathlib import Path
    code = "import selection_translate, sys; sys.exit(bool({'numpy', 'PIL', 'ocr'} & set(sys.modules)))"
    root = Path(st.__file__).parent
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0
