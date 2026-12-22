"""The dimmed screen after Ctrl+Super+Up: which method? And drawing a frame."""
import math

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from frame_logic import Rect  # noqa: E402

VIOLET, CYAN = (0.48, 0.36, 1.0), (0.14, 0.77, 0.90)   # #7b5cff, #23c4e6
CARD_W, CARD_H, CARD_GAP = 300, 170, 28
GRAB_TRIES = 40        # every 50 ms: the shortcut's keys may still be held down
MIN_DRAG = 10          # px; less than this was a click, not a drawing
CARDS = {
    "selection": ("Mouse selection", ("Select text with the mouse,", "read it in a popup.")),
    "frame": ("Reading Frame", ("Draw a frame and move it", "over any text on the screen.")),
}


def rounded(cr, x, y, w, h, r) -> None:
    """Add a rectangle with round corners (radius r) to the cairo path."""
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def transparent_window() -> Gtk.Window:
    """A window without a title bar that never takes focus; we paint all of it."""
    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    win.set_app_paintable(True)
    return win


class Dimmed:
    """Covers all monitors, takes keyboard and mouse, and calls done(answer) once."""

    cursor = "default"

    def __init__(self, done):
        self._done, self._finished, self._tries = done, False, 0
        self.win = transparent_window()
        root = Gdk.get_default_root_window()
        self.win.move(0, 0)
        self.win.resize(root.get_width(), root.get_height())
        self.win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                            | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        for signal, handler in (("draw", self.on_draw), ("button-press-event", self.on_press),
                                ("motion-notify-event", self.on_motion),
                                ("button-release-event", self.on_release),
                                ("key-press-event", self.on_key),
                                ("grab-broken-event", self.on_grab_broken)):
            self.win.connect(signal, handler)
        self._start()

    def _start(self) -> None:
        self.win.show_all()
        GLib.timeout_add(50, self._take_input)

    def _take_input(self) -> bool:
        """Ask X for the keyboard and mouse; if refused for 2 s, give up and undim."""
        if self._finished:
            return False
        display = Gdk.Display.get_default()
        status = display.get_default_seat().grab(
            self.win.get_window(), Gdk.SeatCapabilities.ALL, True,
            Gdk.Cursor.new_from_name(display, self.cursor), None, None)
        if status == Gdk.GrabStatus.SUCCESS:
            return False
        self._tries += 1
        if self._tries >= GRAB_TRIES:
            self.finish(None)
        return not self._finished

    def finish(self, answer) -> None:
        if self._finished:
            return
        self._finished = True
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.win.destroy()
        self._done(answer)

    def on_grab_broken(self, *_) -> None:
        self.finish(None)       # something else took over: never stay dimmed

    def on_key(self, _win, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.finish(None)
        return True

    def on_draw(self, _win, cr) -> bool:
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return True

    def on_press(self, _win, event) -> None:
        pass

    def on_motion(self, _win, event) -> None:
        pass

    def on_release(self, _win, event) -> None:
        pass


class Chooser(Dimmed):
    """Two cards; done("selection"), done("frame") or done(None) when cancelled.

    frame_missing: install command to show if the frame cannot run ("" = it can).
    """

    def __init__(self, done, highlighted: str = "selection", frame_missing: str = ""):
        self.frame_missing = frame_missing
        self.highlighted = "selection" if frame_missing else highlighted
        area = self._monitor_with_mouse()
        x = area.x + (area.width - 2 * CARD_W - CARD_GAP) // 2
        y = area.y + (area.height - CARD_H) // 2
        self.cards = {"selection": Rect(x, y, CARD_W, CARD_H),
                      "frame": Rect(x + CARD_W + CARD_GAP, y, CARD_W, CARD_H)}
        super().__init__(done)

    @staticmethod
    def _monitor_with_mouse():
        display = Gdk.Display.get_default()
        _, x, y = display.get_default_seat().get_pointer().get_position()
        return display.get_monitor_at_point(x, y).get_geometry()

    def card_at(self, x: float, y: float) -> str | None:
        for method, c in self.cards.items():
            if c.x <= x < c.x + c.w and c.y <= y < c.y + c.h:
                return method
        return None

    def _available(self, method: str) -> bool:
        return method == "selection" or not self.frame_missing

    def _highlight(self, method: str) -> None:
        if self._available(method) and method != self.highlighted:
            self.highlighted = method
            self.win.queue_draw()

    def on_press(self, _win, event) -> None:
        method = self.card_at(event.x_root, event.y_root)
        if method is None:
            self.finish(None)
        elif event.button == 1 and self._available(method):
            self.finish(method)

    def on_motion(self, _win, event) -> None:
        method = self.card_at(event.x_root, event.y_root)
        if method:
            self._highlight(method)

    def on_key(self, win, event) -> bool:
        if event.keyval in (Gdk.KEY_Left, Gdk.KEY_KP_Left):
            self._highlight("selection")
        elif event.keyval in (Gdk.KEY_Right, Gdk.KEY_KP_Right):
            self._highlight("frame")
        elif event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.finish(self.highlighted)
        else:
            return super().on_key(win, event)
        return True

    def on_draw(self, win, cr) -> bool:
        super().on_draw(win, cr)
        first = self.cards["selection"]      # dark sheet, so the words stay readable
        rounded(cr, first.x - 36, first.y - 74, 2 * CARD_W + CARD_GAP + 72, CARD_H + 138, 22)
        cr.set_source_rgba(0.07, 0.07, 0.09, 0.93)
        cr.fill()
        for method, card in self.cards.items():
            self._draw_card(cr, method, card)
        x, y = self.cards["selection"].x, self.cards["selection"].y
        middle = x + CARD_W + CARD_GAP / 2
        self._text(cr, "How do you want to translate?", middle, y - 30, 20, 1, bold=True)
        self._text(cr, "←  →  and Enter, or click   ·   Esc cancels",
                   middle, y + CARD_H + 38, 13, 0.75)
        return True

    @staticmethod
    def _text(cr, text, middle, y, size, alpha, bold=False) -> None:
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL,
                            cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(size)
        cr.set_source_rgba(1, 1, 1, alpha)
        cr.move_to(middle - cr.text_extents(text).x_advance / 2, y)
        cr.show_text(text)

    def _draw_card(self, cr, method, card) -> None:
        title, lines = CARDS[method]
        available = self._available(method)
        colours = cairo.LinearGradient(card.x, card.y, card.x + card.w, card.y + card.h)
        colours.add_color_stop_rgb(0, *VIOLET)
        colours.add_color_stop_rgb(1, *CYAN)
        rounded(cr, card.x, card.y, card.w, card.h, 14)
        cr.set_source_rgb(0.13, 0.13, 0.16)
        cr.fill_preserve()
        if method == self.highlighted:
            cr.set_source(colours)
            cr.set_line_width(4)
        else:
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.set_line_width(1)
        cr.stroke()
        middle, alpha = card.x + card.w / 2, 1 if available else 0.4
        # little picture: marked words, or a frame around lines of text
        if method == "selection":
            cr.set_source_rgba(*VIOLET, 0.55 * alpha)
            cr.rectangle(middle - 34, card.y + 33, 52, 12)
            cr.fill()
        else:
            rounded(cr, middle - 44, card.y + 22, 88, 36, 6)
            cr.set_source(colours) if available else cr.set_source_rgba(1, 1, 1, 0.3)
            cr.set_line_width(3)
            cr.stroke()
        cr.set_source_rgba(1, 1, 1, 0.8 * alpha)
        cr.set_line_width(2)
        for i, length in enumerate((68, 60)):
            cr.move_to(middle - 34, card.y + 34 + i * 12)
            cr.rel_line_to(length, 0)
            cr.stroke()
        self._text(cr, title, middle, card.y + 92, 17, alpha, bold=True)
        if not available:
            lines = ("Needs a few packages. In a terminal:", self.frame_missing)
        for i, line in enumerate(lines):
            size = 12 if available else 11
            self._text(cr, line, middle, card.y + 120 + i * 18, size, 0.75 if available else 0.85)


class AreaPicker(Dimmed):
    """Drag a rectangle, like an area screenshot; done((x, y, w, h)) or done(None)."""

    cursor = "crosshair"

    def __init__(self, done):
        self.start = self.now = None      # (x, y) where the drag began / is now
        super().__init__(done)

    def _area(self) -> tuple[int, int, int, int]:
        (x1, y1), (x2, y2) = self.start, self.now
        return min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)

    def on_draw(self, win, cr) -> bool:
        super().on_draw(win, cr)
        if self.start:
            x, y, w, h = self._area()
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, 0)
            cr.rectangle(x, y, w, h)
            cr.fill()
            cr.set_source_rgba(*VIOLET, 1)
            cr.set_line_width(2)
            cr.rectangle(x - 1, y - 1, w + 2, h + 2)
            cr.stroke()
        return True

    def on_press(self, _win, event) -> None:
        if event.button == 3:
            self.finish(None)
        elif event.button == 1:
            self.start = self.now = (int(event.x_root), int(event.y_root))

    def on_motion(self, _win, event) -> None:
        if self.start:
            self.now = (int(event.x_root), int(event.y_root))
            self.win.queue_draw()

    def on_release(self, _win, event) -> None:
        if not self.start:
            return
        self.now = (int(event.x_root), int(event.y_root))
        area = self._area()
        if area[2] >= MIN_DRAG and area[3] >= MIN_DRAG:
            self.finish(area)
        else:
            self.start = self.now = None   # just a click: draw again
            self.win.queue_draw()
