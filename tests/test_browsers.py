from browsers import apply_browser_choices, browser_enabled, installed_browsers


def test_installed_browsers_only_lists_found_ones():
    found = {"firefox", "google-chrome"}
    langs = installed_browsers(which=lambda exe: f"/usr/bin/{exe}" if exe in found else None)
    assert langs == [("firefox", "Firefox"), ("google-chrome", "Google Chrome")]


def test_browser_already_ignored_is_listed_even_if_not_found():
    # so the user can switch it back on
    langs = installed_browsers(which=lambda exe: None, ignore_apps=["brave"])
    assert langs == [("brave", "Brave")]


def test_browser_enabled_reads_ignore_list():
    assert browser_enabled("firefox", [])
    assert not browser_enabled("firefox", ["Firefox"])


def test_apply_choices_adds_and_removes_and_keeps_custom_entries():
    result = apply_browser_choices(["code", "firefox"], {"firefox": True, "google-chrome": False})
    assert result == ["code", "google-chrome"]


def test_apply_choices_does_not_duplicate():
    assert apply_browser_choices(["firefox"], {"firefox": False}) == ["firefox"]
