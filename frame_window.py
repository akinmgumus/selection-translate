"""The Reading Frame: a see-through frame that translates the text inside it."""
import math
import sys
import threading

import cairo
import gi
import numpy as np

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from chooser import CYAN, VIOLET, rounded, transparent_window  # noqa: E402
from engines import TranslateError, load_config, translate_auto  # noqa: E402
from frame_logic import (BAND, CLOSE_X, GRAB, LOCK_X, SWITCH_X, TAB_H, TAB_W, TAB_X,  # noqa: E402
                         Rect, StillWatcher, allowed_area, hit_zone, keep_on_screen, resize_rect)
from ocr import installed_languages, read_picture, tesseract_languages  # noqa: E402
from placement import place_popup  # noqa: E402
from textclean import MAX_CHARS, should_translate  # noqa: E402

TICK_MS = 250             # how often we look inside the frame
MIN_CONFIDENCE = 55       # below this the text is not sent
RADIUS = 14               # of the border's outer corners
GLOW = 12                 # how far the glow reaches outside the border, px
SIDE = GLOW + BAND        # window edge -> inside: left, right and bottom
TOP = TAB_H + BAND        # window edge -> inside: top
PANEL_MIN_W, PANEL_MIN_H = 280, 90
PANEL_BORDER = 2          # the panel's border: 1 px on both sides

CSS = b"""
.st-panel { background-color: @theme_base_color; border: 1px solid #7b5cff; font-size: 110%; }
"""


def monitors() -> list[Rect]:
    display = Gdk.Display.get_default()
    boxes = [display.get_monitor(i).get_geometry() for i in range(display.get_n_monitors())]
    return [Rect(b.x, b.y, b.width, b.height) for b in boxes]


def grab(rect: Rect) -> np.ndarray | None:
    """Picture of that part of the screen: greyscale array, shape (h, w), 0-255."""
    pix = Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), *rect)
    if pix is None:
        return None
    w, h, channels, stride = (pix.get_width(), pix.get_height(), pix.get_n_channels(),
                              pix.get_rowstride())
    raw = np.frombuffer(pix.get_pixels(), dtype=np.uint8)
    # rows are padded to `stride` bytes; cut the padding off, then average R, G, B
    rows = np.stack([raw[r * stride: r * stride + w * channels] for r in range(h)])
    return rows.reshape(h, w, channels)[:, :, :3].mean(axis=2).astype(np.uint8)


class Panel(Gtk.Window):
    """The translation, hanging under the frame."""

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        self.get_style_context().add_class("st-panel")
        self.get_style_context().add_provider(css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.label = Gtk.Label(xalign=0, yalign=0, wrap=True, margin=10)
        self.label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.add(self.label)
        self.add(self.scroller)
        self.area: Rect | None = None      # where it is on the screen

    def get_text(self) -> str:
        return self.label.get_text()

    def show_text(self, text: str, frame: Rect) -> None:
        width = max(frame.w + 2 * BAND, PANEL_MIN_W)
        self.scroller.show_all()
        self.label.set_text(text)
        self.label.set_size_request(-1, -1)
        # GTK counts the label's own margins in both the width and the height here
        wanted = self.label.get_preferred_height_for_width(width - PANEL_BORDER)[1] + PANEL_BORDER
        screen = Gdk.Display.get_default().get_monitor_at_point(
            frame.x + frame.w // 2, frame.y + frame.h // 2).get_workarea()
        width = min(width, screen.width)
        x, y, height = place_popup(
            frame.x - BAND, frame.y - BAND - TAB_H, frame.y + frame.h + BAND, width, wanted,
            screen.width, screen.height, gap=GRAB + 2, line_h=4,
            screen_x=screen.x, screen_y=screen.y)
        if height < min(wanted, PANEL_MIN_H) or y + height > screen.y + screen.height:
            # No room above or below: lie over the bottom of the frame.
            height = min(wanted, screen.height * 2 // 5)
            y = screen.y + screen.height - height
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER if height >= wanted
                                 else Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_size_request(width - PANEL_BORDER, height - PANEL_BORDER)
        self.area = Rect(x, y, width, height)
        self.resize(width, height)
        self.move(x, y)
        self.show()


class Frame:
    """The window, its buttons, and the look -> read -> translate loop.

    rect: the see-through inside, in screen pixels. on_close(): × was clicked.
    """

    def __init__(self, rect: Rect, on_close):
        self.rect = keep_on_screen(Rect(*rect), monitors())
        self.on, self.locked, self.direction = True, False, ""
        self._on_close = on_close
        self._drag = None                  # (zone, mouse x, mouse y, rect) at the press
        self._suspended = self._closed = False
        self.watcher = StillWatcher()
        self.request = 0                   # goes up whenever older answers become useless
        self._last = (None, ())            # (what was sent, its answer)
        self.panel = Panel()
        self.win = transparent_window()
        self.win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                            | Gdk.EventMask.POINTER_MOTION_MASK)
        for signal, handler in (("draw", self.on_draw), ("button-press-event", self.on_press),
                                ("motion-notify-event", self.on_motion),
                                ("button-release-event", self.on_release)):
            self.win.connect(signal, handler)
        self._place()
        self.win.show_all()
        GLib.timeout_add(TICK_MS, self.tick)

    # --- used by the app ----------------------------------------------------
    def suspend(self) -> None:
        """Step aside while the screen is dimmed."""
        self._suspended = True
        self.moved()
        self.win.hide()

    def resume(self) -> None:
        self._suspended = False
        self.moved()
        self.win.show_all()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self.request += 1
            self.panel.destroy()
            self.win.destroy()

    # --- window ---------------------------------------------------------------
    def _place(self) -> None:
        x, y, w, h = self.rect
        self.win.move(x - SIDE, y - TOP)
        self.win.resize(w + 2 * SIDE, h + TOP + SIDE)
        # Only this region gets the mouse; everything else reaches the app underneath.
        reach = BAND if self.locked else BAND + GRAB
        ours = cairo.Region(cairo.RectangleInt(SIDE - reach, TOP - reach, w + 2 * reach, h + 2 * reach))
        ours.union(cairo.RectangleInt(SIDE + TAB_X, 0, TAB_W, TAB_H))
        ours.subtract(cairo.RectangleInt(SIDE, TOP, w, h))
        self.win.input_shape_combine_region(ours)

    def _colours(self, x1, y1, x2, y2, alpha):
        gradient = cairo.LinearGradient(x1, y1, x2, y2)
        first, second = (VIOLET, CYAN) if self.on else ((0.55, 0.55, 0.58), (0.62, 0.62, 0.66))
        gradient.add_color_stop_rgba(0, *first, alpha)
        gradient.add_color_stop_rgba(1, *second, alpha)
        return gradient

    def on_draw(self, _win, cr) -> bool:
        w, h = self.rect.w, self.rect.h
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        left, top = SIDE - BAND, TOP - BAND
        outer_w, outer_h = w + 2 * BAND, h + 2 * BAND
        radius = min(RADIUS, outer_h / 2)

        def ring(grow):      # path: border grown outwards by `grow`, minus the inside
            rounded(cr, left - grow, top - grow, outer_w + 2 * grow, outer_h + 2 * grow, radius + grow)
            rounded(cr, SIDE, TOP, w, h, radius - BAND)

        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        if self.on:          # soft glow: many faint rings on top of each other
            for grow in range(1, GLOW + 1):
                ring(grow)
                cr.set_source(self._colours(0, 0, outer_w, outer_h, 0.035))
                cr.fill()
        # The band replaces the glow below it, so it stays exactly half-opaque.
        cr.set_operator(cairo.OPERATOR_SOURCE)
        ring(0)
        cr.set_source(self._colours(left, top, left + outer_w, top + outer_h, 0.5))
        cr.fill()
        cr.set_operator(cairo.OPERATOR_OVER)
        self._draw_tab(cr, SIDE + TAB_X)
        return True

    def _draw_tab(self, cr, x) -> None:
        cr.save()
        cr.rectangle(x, 0, TAB_W, TAB_H)
        cr.clip()
        rounded(cr, x, 0, TAB_W, TAB_H + 8, 8)       # round on top, flat below
        cr.set_source(self._colours(x, 0, x + TAB_W, 0, 1))
        cr.fill()
        cr.restore()
        cr.set_source_rgb(1, 1, 1)
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11)
        cr.move_to(x + 10, 16)
        cr.show_text((self.direction or self._target()) if self.on else "PAUSED")
        # padlock: bright and shut, or faint with its shackle swung open
        lock = x + LOCK_X + 8
        cr.set_source_rgba(1, 1, 1, 1 if self.locked else 0.65)
        cr.rectangle(lock, 11, 10, 8)
        cr.fill()
        cr.set_line_width(1.8)
        shackle = lock + 5 if self.locked else lock + 11
        cr.arc(shackle, 9, 3, math.pi, 2 * math.pi)
        cr.line_to(shackle + 3, 11 if self.locked else 9)
        cr.move_to(shackle - 3, 9)
        cr.line_to(shackle - 3, 11)
        cr.stroke()
        # switch
        cr.set_source_rgba(1, 1, 1, 0.4)
        rounded(cr, x + SWITCH_X + 6, 5, 30, 14, 7)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.arc(x + SWITCH_X + (29 if self.on else 13), 12, 5, 0, 2 * math.pi)
        cr.fill()
        # close
        cr.set_line_width(2)
        middle = x + (CLOSE_X + TAB_W) / 2
        for side in (-1, 1):
            cr.move_to(middle - 4 * side, 8)
            cr.line_to(middle + 4 * side, 16)
        cr.stroke()

    @staticmethod
    def _target() -> str:
        return "→ " + load_config()["my_language"].upper()

    # --- mouse ------------------------------------------------------------------
    def _zone(self, event) -> str:
        return hit_zone(int(event.x_root) - self.rect.x, int(event.y_root) - self.rect.y,
                        self.rect.w, self.rect.h, self.locked)

    def on_press(self, _win, event) -> None:
        if event.button != 1 or event.type != Gdk.EventType.BUTTON_PRESS:
            return                         # a double click also sends a second event type
        zone = self._zone(event)
        if zone == "close":
            self._on_close()
        elif zone == "switch":
            self.on = not self.on
            self.moved()
            self.win.queue_draw()
        elif zone == "lock":
            self.locked = not self.locked
            self._place()
            self.win.queue_draw()
        elif zone:
            self._drag = (zone, int(event.x_root), int(event.y_root), self.rect)

    def on_motion(self, _win, event) -> None:
        if self._drag is None:
            self._show_cursor(self._zone(event))
            return
        zone, x, y, start = self._drag
        dx, dy = int(event.x_root) - x, int(event.y_root) - y
        if zone == "move":
            rect = keep_on_screen(start._replace(x=start.x + dx, y=start.y + dy), monitors())
        else:
            rect = resize_rect(start, zone, dx, dy, allowed_area(monitors()))
        if rect != self.rect:
            self.rect = rect
            self.moved()
            self._place()
            self.win.queue_draw()

    def on_release(self, _win, _event) -> None:
        self._drag = None

    def _show_cursor(self, zone: str) -> None:
        name = {"move": "move", "": "default"}.get(zone, "pointer" if len(zone) > 2
                                                   else f"{zone}-resize")
        window = self.win.get_window()
        if window is not None:
            window.set_cursor(Gdk.Cursor.new_from_name(window.get_display(), name))

    # --- look, wait until still, read, translate ----------------------------------
    def moved(self) -> None:
        """Something changed: hide the translation, ignore answers on their way."""
        self.watcher.reset()
        self.request += 1
        self.panel.hide()

    def panel_hole(self) -> Rect | None:
        """The part of the picture covered by our own panel, or None."""
        if not self.panel.get_visible():
            return None
        p = self.panel.area
        return Rect(p.x - self.rect.x, p.y - self.rect.y, p.w, p.h)

    def tick(self) -> bool:
        if self._closed:
            return False                   # stops the timer
        try:
            if self.on and not self._drag and not self._suspended:
                self._look()
        except Exception as exc:           # never let one bad look stop the timer
            print(f"[reading-frame] {exc!r}", file=sys.stderr)
        return True

    def _look(self) -> None:
        picture = grab(self.rect)
        if picture is None:
            return
        state = self.watcher.look(picture, self.panel_hole())
        if state == "moved":
            self.request += 1
            self.panel.hide()
        elif state == "ready":
            self.run_in_background(self._work, self.request, picture)

    def run_in_background(self, work, *args) -> None:
        threading.Thread(target=work, args=args, daemon=True).start()

    def _work(self, request: int, picture: np.ndarray) -> None:
        # Runs off the GTK thread; the answer goes back through GLib.idle_add.
        try:
            message, direction = self._read_and_translate(request, picture)
        except TranslateError as exc:
            message, direction = f"Translation failed: {exc}", ""
        except Exception as exc:
            message, direction = f"Could not read the text: {type(exc).__name__}", ""
        if message:
            GLib.idle_add(self.on_answer, request, message, direction)

    def _read_and_translate(self, request: int, picture: np.ndarray) -> tuple[str, str]:
        """-> (what to show, language direction); ("", "") if it is no longer wanted."""
        config = load_config()
        mine, second = config["my_language"], config["second_language"]
        text, confidence = read_picture(
            picture, tesseract_languages(mine, second, installed_languages()))
        if len(text) > MAX_CHARS:
            return "Too much text in the frame. Make it smaller.", ""
        if not should_translate(text, None):
            return "No text found in the frame.", ""
        if confidence < MIN_CONFIDENCE:
            return "Couldn't read this clearly.", ""
        key = (text, mine, second, config["engine"])
        last_key, last_answer = self._last
        if key == last_key:
            return last_answer
        if request != self.request:
            return "", ""                  # moved while reading: spend nothing
        result = translate_auto(text, config)
        message = result.text + (f"\n\nGoogle · {result.notice}" if result.notice else "")
        answer = message, f"{result.source.upper()} → {result.target.upper()}"
        if not result.notice:              # after a fallback, try DeepL again next time
            self._last = key, answer
        return answer

    def on_answer(self, request: int, message: str, direction: str) -> bool:
        if request == self.request and not self._closed:
            if direction and direction != self.direction:
                self.direction = direction
                self.win.queue_draw()
            self.panel.show_text(message, self.rect)
        return False                       # run once
