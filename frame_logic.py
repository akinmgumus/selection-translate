"""Rules of the Reading Frame (no GTK): what the mouse is on, resizing, staying
on the screen, and noticing when the picture inside has stopped changing."""
import shutil
from importlib.util import find_spec
from typing import NamedTuple

BAND = 5                  # thickness of the coloured border, px
GRAB = 6                  # extra px outside the border that still grab an edge
CORNER = 18               # this close to a corner, an edge counts as the corner
MIN_W, MIN_H = 240, 30    # smallest inside size; the tab must fit

TAB_X, TAB_W, TAB_H = 12, 200, 24          # the tab on top, from the inside's left edge
LOCK_X, SWITCH_X, CLOSE_X = 98, 124, 170   # where its buttons start, from the tab's left

STILL_LOOKS = 2           # unchanged looks in a row before reading
PIXEL_STEP = 24           # a pixel changed if its brightness moved more than this (0-255)
CHANGED_SHARE = 0.004     # the picture changed if more than this share of pixels did


class Rect(NamedTuple):
    """A rectangle in screen pixels. For a frame: its see-through inside."""
    x: int
    y: int
    w: int
    h: int


def hit_zone(px: int, py: int, w: int, h: int, locked: bool) -> str:
    """What is at (px, py), measured from the top-left corner of the inside?

    "lock" / "switch" / "close": the tab's buttons; "move": drag to move;
    "n", "ne", ... "nw": drag to resize; "": not ours.
    """
    if -BAND - TAB_H <= py < -BAND:
        on_tab = px - TAB_X
        if 0 <= on_tab < TAB_W:
            if on_tab >= CLOSE_X:
                return "close"
            if on_tab >= SWITCH_X:
                return "switch"
            return "lock" if on_tab >= LOCK_X else "move"
    if 0 <= px < w and 0 <= py < h:
        return ""
    reach = BAND if locked else BAND + GRAB
    if not (-reach <= px < w + reach and -reach <= py < h + reach):
        return ""
    if locked:
        return "move"
    near = min(CORNER, h // 3)     # low frames keep a piece of plain side edge
    vertical = "n" if py < near else "s" if py >= h - near else ""
    horizontal = "w" if px < CORNER else "e" if px >= w - CORNER else ""
    return vertical + horizontal


def allowed_area(monitors: list[Rect]) -> Rect:
    """Where a frame's inside may be, so that its border and tab stay visible."""
    left, top = min(m.x for m in monitors), min(m.y for m in monitors)
    right, bottom = max(m.x + m.w for m in monitors), max(m.y + m.h for m in monitors)
    return Rect(left + BAND, top + BAND + TAB_H,
                right - left - 2 * BAND, bottom - top - 2 * BAND - TAB_H)


def resize_rect(rect: Rect, zone: str, dx: int, dy: int, area: Rect) -> Rect:
    """`rect` after dragging its `zone` edge/corner by (dx, dy); the other side stays."""
    left, top, right, bottom = rect.x, rect.y, rect.x + rect.w, rect.y + rect.h
    if "w" in zone:
        left = min(max(left + dx, area.x), right - MIN_W)
    if "e" in zone:
        right = max(min(right + dx, area.x + area.w), left + MIN_W)
    if "n" in zone:
        top = min(max(top + dy, area.y), bottom - MIN_H)
    if "s" in zone:
        bottom = max(min(bottom + dy, area.y + area.h), top + MIN_H)
    return Rect(left, top, right - left, bottom - top)


def _fit(rect: Rect, area: Rect) -> Rect:
    w = max(MIN_W, min(rect.w, area.w))
    h = max(MIN_H, min(rect.h, area.h))
    x = max(area.x, min(rect.x, area.x + area.w - w))
    y = max(area.y, min(rect.y, area.y + area.h - h))
    return Rect(x, y, w, h)


def keep_on_screen(rect: Rect, monitors: list[Rect]) -> Rect:
    """Move (and if needed resize) `rect` so that it is on the screen with its tab."""
    fitted = _fit(rect, allowed_area(monitors))
    tab_x, tab_y = fitted.x + TAB_X + TAB_W // 2, fitted.y - BAND - TAB_H // 2

    def distance(m: Rect) -> int:      # from the middle of the tab to this monitor
        return (max(m.x - tab_x, 0, tab_x - (m.x + m.w - 1))
                + max(m.y - tab_y, 0, tab_y - (m.y + m.h - 1)))

    nearest = min(monitors, key=distance)
    return fitted if distance(nearest) == 0 else _fit(fitted, allowed_area([nearest]))


class StillWatcher:
    """Compares each picture with the one before it; says when to read the text."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._last, self._still = None, 0

    def look(self, picture, hole: Rect | None = None) -> str:
        """picture: greyscale array (h, w). hole: part to ignore (our own panel).

        "moved": it changed; "wait": unchanged, not long enough yet;
        "ready": now read it (said once); "done": still the same as when read.
        """
        if self._last is None or self._differs(picture, hole):
            self._last, self._still = picture, 0
            return "moved"
        self._still += 1
        if self._still < STILL_LOOKS:
            return "wait"
        return "ready" if self._still == STILL_LOOKS else "done"

    def _differs(self, picture, hole: Rect | None) -> bool:
        if picture.shape != self._last.shape:
            return True
        # brightness is 0-255 in uint8; int16 so that 10 - 20 does not wrap to 246
        changed = abs(picture.astype("int16") - self._last.astype("int16")) > PIXEL_STEP
        if hole is not None:
            changed[max(hole.y, 0): max(hole.y + hole.h, 0),
                    max(hole.x, 0): max(hole.x + hole.w, 0)] = False
        return bool(changed.mean() > CHANGED_SHARE)


def missing_packages() -> list[str]:
    """Ubuntu packages the Reading Frame still needs ([] = ready to use)."""
    missing = [] if shutil.which("tesseract") else ["tesseract-ocr"]
    return missing + [package for module, package in
                      (("numpy", "python3-numpy"), ("PIL", "python3-pil"))
                      if find_spec(module) is None]
