import numpy as np
import pytest

import frame_logic as fl
from frame_logic import Rect, StillWatcher, hit_zone, keep_on_screen, resize_rect

W, H = 400, 100
ONE = [Rect(0, 0, 1920, 1080)]
STACKED = [Rect(0, 0, 1920, 1080), Rect(0, 1080, 1920, 1080)]
AREA = fl.allowed_area(ONE)


# --- which part of the frame is the mouse on? (coordinates start at the inside's corner)
@pytest.mark.parametrize("point, zone", [
    ((200, -3), "n"), ((200, 102), "s"), ((-3, 50), "w"), ((402, 50), "e"),
    ((-3, -3), "nw"), ((402, -3), "ne"), ((-3, 102), "sw"), ((402, 102), "se"),
    ((10, 103), "sw"),                 # near a corner counts as the corner
    ((-10, 50), "w"), ((-12, 50), ""), # 6 px outside the 5 px band still grabs, 7 does not
    ((200, 50), ""),                   # the middle belongs to the app underneath
])
def test_unlocked_edges_and_corners_resize(point, zone):
    assert hit_zone(*point, W, H, locked=False) == zone


@pytest.mark.parametrize("point, zone", [
    ((200, -3), "move"), ((402, 102), "move"), ((-10, 50), ""), ((200, 50), "")])
def test_locked_band_moves(point, zone):
    assert hit_zone(*point, W, H, locked=True) == zone


@pytest.mark.parametrize("locked", [True, False])
def test_tab_moves_and_has_three_buttons(locked):
    y = -fl.BAND - fl.TAB_H // 2
    left = fl.TAB_X
    assert hit_zone(left + 20, y, W, H, locked) == "move"
    assert hit_zone(left + fl.LOCK_X + 5, y, W, H, locked) == "lock"
    assert hit_zone(left + fl.SWITCH_X + 5, y, W, H, locked) == "switch"
    assert hit_zone(left + fl.CLOSE_X + 5, y, W, H, locked) == "close"
    assert hit_zone(left + fl.TAB_W + 5, y, W, H, locked) == ""


def test_tab_fits_on_the_smallest_frame():
    assert fl.TAB_X + fl.TAB_W <= fl.MIN_W


# --- resizing
def test_resize_keeps_the_opposite_side_still():
    r = Rect(500, 500, 400, 100)
    assert resize_rect(r, "se", 30, 20, AREA) == (500, 500, 430, 120)
    assert resize_rect(r, "nw", -30, -20, AREA) == (470, 480, 430, 120)
    assert resize_rect(r, "e", 30, 99, AREA) == (500, 500, 430, 100)


def test_resize_stops_at_the_smallest_size():
    r = Rect(500, 500, 400, 100)
    assert resize_rect(r, "nw", 999, 999, AREA) == (660, 570, 240, 30)
    assert resize_rect(r, "se", -999, -999, AREA) == (500, 500, 240, 30)


def test_resize_stops_at_the_screen_edge():
    r = Rect(500, 500, 400, 100)
    small = resize_rect(r, "nw", -999, -999, AREA)
    assert small == (fl.BAND, fl.BAND + fl.TAB_H, 900 - fl.BAND, 600 - fl.BAND - fl.TAB_H)


# --- staying on the screen
def test_keep_on_screen_leaves_a_good_place_alone():
    assert keep_on_screen(Rect(500, 500, 400, 100), ONE) == (500, 500, 400, 100)
    assert keep_on_screen(Rect(500, 1050, 400, 100), STACKED) == (500, 1050, 400, 100)


def test_keep_on_screen_tab_reachable_at_the_top():
    assert keep_on_screen(Rect(-50, -50, 400, 100), ONE)[:2] == (fl.BAND, fl.BAND + fl.TAB_H)


def test_keep_on_screen_bottom_right():
    r = keep_on_screen(Rect(1900, 1070, 400, 100), ONE)
    assert (r.x + r.w + fl.BAND, r.y + r.h + fl.BAND) == (1920, 1080)


def test_keep_on_screen_shrinks_what_is_too_big_and_grows_what_is_too_small():
    r = keep_on_screen(Rect(0, 0, 1920, 1080), ONE)
    assert (r.w, r.h) == (1920 - 2 * fl.BAND, 1080 - 2 * fl.BAND - fl.TAB_H)
    r = keep_on_screen(Rect(100, 100, 20, 5), ONE)
    assert (r.w, r.h) == (240, 30)


def test_keep_on_screen_not_in_a_hole_between_monitors():
    # small monitor beside a tall one: below the small one there is no screen
    monitors = [Rect(0, 0, 1000, 600), Rect(1000, 0, 1000, 1200)]
    r = keep_on_screen(Rect(100, 1000, 300, 100), monitors)
    assert r.y + r.h + fl.BAND <= 600 or r.x >= 1000


# --- has the picture stopped changing?
def picture(value=255):
    return np.full((50, 200), value, np.uint8)


def test_ready_once_after_two_unchanged_looks():
    w = StillWatcher()
    looks = [w.look(picture()) for _ in range(5)]
    assert looks == ["moved", "wait", "ready", "done", "done"]


def test_change_starts_over():
    w = StillWatcher()
    for _ in range(4):
        w.look(picture())
    assert w.look(picture(0)) == "moved"
    assert [w.look(picture(0)), w.look(picture(0))] == ["wait", "ready"]


def test_blinking_cursor_is_not_a_change():
    w = StillWatcher()
    w.look(picture())
    blink = picture()
    blink[10:25, 5:7] = 0                # 30 of 10 000 pixels
    assert w.look(blink) == "wait"


def test_other_size_is_a_change():
    w = StillWatcher()
    w.look(picture())
    assert w.look(np.full((60, 200), 255, np.uint8)) == "moved"


def test_masked_area_is_ignored():
    w = StillWatcher()
    for _ in range(3):
        w.look(picture())
    covered = picture()
    covered[20:, :] = 0                  # our own panel now lies over the frame
    assert w.look(covered, hole=Rect(0, 20, 200, 30)) == "done"
    assert w.look(covered) == "moved"


def test_missing_packages(monkeypatch):
    monkeypatch.setattr(fl.shutil, "which", lambda _name: None)
    monkeypatch.setattr(fl, "find_spec", lambda name: None if name == "PIL" else object())
    assert fl.missing_packages() == ["tesseract-ocr", "python3-pil"]
