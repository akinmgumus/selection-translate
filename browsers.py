"""Which web browsers exist on this computer, and whether we translate in them.

A browser is turned off by putting its name into `ignore_apps` (matched against
the window's class name, case-insensitive substring), so users who rely on a
browser translation extension can leave that browser to it.
"""
import shutil
from typing import Callable

# (name matched in the window class, display name, executables to look for)
KNOWN_BROWSERS = (
    ("firefox", "Firefox", ("firefox",)),
    ("google-chrome", "Google Chrome", ("google-chrome", "google-chrome-stable")),
    ("chromium", "Chromium", ("chromium", "chromium-browser")),
    ("brave", "Brave", ("brave-browser", "brave")),
    ("microsoft-edge", "Microsoft Edge", ("microsoft-edge", "microsoft-edge-stable")),
    ("vivaldi", "Vivaldi", ("vivaldi", "vivaldi-stable")),
    ("opera", "Opera", ("opera",)),
)


def installed_browsers(which: Callable[[str], str | None] = shutil.which,
                       ignore_apps: list[str] | None = None) -> list[tuple[str, str]]:
    """(match name, display name) of browsers found on this computer, plus any
    browser already in ignore_apps (so it can be switched back on)."""
    ignored = {app.lower() for app in (ignore_apps or [])}
    return [(match, name) for match, name, exes in KNOWN_BROWSERS
            if match in ignored or any(which(exe) for exe in exes)]


def browser_enabled(match: str, ignore_apps: list[str]) -> bool:
    """True if we translate in this browser (it is not in the ignore list)."""
    return match.lower() not in {app.lower() for app in ignore_apps}


def apply_browser_choices(ignore_apps: list[str], choices: dict[str, bool]) -> list[str]:
    """New ignore list: enabled browsers removed, disabled ones added, every
    other entry (e.g. a hand-added "code") kept in order."""
    result = [app for app in ignore_apps
              if not (app.lower() in choices and choices[app.lower()])]
    for match, enabled in choices.items():
        if not enabled and match not in {app.lower() for app in result}:
            result.append(match)
    return result
