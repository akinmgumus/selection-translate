# Selection Translate

Select text with the mouse anywhere on your Linux desktop — a PDF in Evince,
a terminal, an editor — and a small popup shows its translation right under
the selection. Where text can't be selected (scanned pages, pictures),
put the **Reading Frame** over it instead. Built for reading English technical papers in Turkish — and
usable with [any language DeepL supports](#use-it-with-your-language).

- Text in **any language → your language**, and your language → a second
  language (default: everything → Turkish, Turkish → English); 100+ languages
- Pick engine (DeepL or free Google) and languages in a small window: **Ctrl+Super+→**
- Popup sized to the text: small for a word, larger for a paragraph; never
  covers the text you selected
- Fixes PDF copy artefacts before translating (broken lines, `optimi-⏎zation`)
- Mouse selections only — keyboard selections (Shift+arrows, Ctrl+A) are ignored
- Works in browsers too — switch it off per browser if you already use a
  translation extension there
- **Reading Frame**: a see-through frame that translates whatever text is inside it
- **Ctrl+Super+↑** asks which method to use, **Ctrl+Super+↓** turns it off
  (Super = Windows key)

Translations come from the **DeepL API** (bring your own free key). Without a
key it falls back to Google Translate's free web endpoint, which is noticeably
less fluent.

## Requirements

- Linux with an **X11** session (Ubuntu GNOME on Xorg; Wayland is not supported)
- Python 3.10+, GTK 3 bindings, `requests`, `notify-send`

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 python3-requests libnotify-bin
```

For the Reading Frame (optional; mouse selection works without these):

```bash
sudo apt install tesseract-ocr python3-numpy python3-pil
```

It reads English out of the box. To read your own language too, add its Tesseract
package, e.g. `tesseract-ocr-tur` for Turkish or `tesseract-ocr-deu` for German.

## Install

```bash
git clone https://github.com/akinmgumus/selection-translate.git
cd selection-translate
./install.sh
```

This adds an autostart entry (it starts at login), "Selection Translate" On/Off
and Languages launchers in the Activities search, and the keyboard shortcuts,
then starts it.

## DeepL API key (recommended)

1. Create a free account at <https://www.deepl.com/en/developers> and choose
   **DeepL API Free**.
2. Copy your key from **Account → API Keys**. Free keys end in `:fx`.
3. Press **Ctrl+Super+→**, choose **Engine: DeepL**, paste the key and **Save**.
   The key is stored only on your machine (`~/.config/selection-translate/config.json`,
   readable only by you), never in this repository.

Or edit the config by hand:

```bash
mkdir -p ~/.config/selection-translate
cp config.example.json ~/.config/selection-translate/config.json
chmod 600 ~/.config/selection-translate/config.json
nano ~/.config/selection-translate/config.json   # paste your key
```

The config is re-read on every translation; no restart needed.

**Limits:** DeepL API Free has a monthly character quota (advertised as
500,000 characters; your account page shows your exact limit). Every character
you send counts, including spaces. When the quota is used up DeepL stops
answering until the next month — nothing is charged.

## Settings

Press **Ctrl+Super+→** (or open **"Selection Translate: Languages"** from the
Activities search):

![Settings window](images/settings-window.png)

- **Engine** — DeepL (paste your key) or Google Translate (free, no key)
- **My language / Second language** — see [Use it with your language](#use-it-with-your-language)
- **Translate in browsers** — every browser found on your computer is listed and
  switched on. Untick a browser if you already use a translation extension there
  (e.g. Simple Translate in Firefox), so the two don't both pop up.

Changes apply immediately; no restart needed.

## Engines and automatic fallback

| Engine | Key | Quality |
|---|---|---|
| **DeepL** | your free DeepL API key | fluent, context-aware |
| **Google Translate** | none | older free endpoint, more literal |

Switch any time in the settings window (**Ctrl+Super+→ → Engine**). Your DeepL
key is kept when you switch to Google, so switching back is one click.

**Automatic fallback:** if DeepL stops answering because the monthly limit is
used up or the key is rejected, the translation is done by Google instead and
the popup header warns you in orange, e.g. `EN → TR · Google · DeepL limit reached`.
When the new month starts, DeepL is used again automatically.

## Use it with your language

It works with **every language DeepL supports** (100+); Turkish is only the
default. Two settings decide the direction:

- **My language** — every selection, in any language, is translated into it
- **Second language** — used when the selected text already *is* in My language

Press **Ctrl+Super+→** (or open **"Selection Translate: Languages"** from the
Activities search), pick both languages, and **Save**. No restart needed.

```
┌ Selection Translate — Languages ─────────┐
│ My language:       [ Turkish          ▾ ] │
│ Second language:   [ English (American)▾ ] │
│                         [Cancel] [Save]   │
└───────────────────────────────────────────┘
```

Examples (the window lists every available language — these are only examples):

| You are… | My language | Second language | Result |
|---|---|---|---|
| Turkish (default) | Turkish | English | anything → TR, TR → EN |
| German | German | English | anything → DE, DE → EN |
| Japanese | Japanese | English (British) | anything → JA, JA → EN-GB |

The list comes live from DeepL when a key is set, otherwise from a built-in
copy. You can also set `my_language` / `second_language` in `config.json` with
codes from DeepL's
[supported languages list](https://developers.deepl.com/docs/getting-started/supported-languages)
(`de`, `ja`, `en-gb`, `pt-pt`, …). If DeepL does not support your language, set
`"engine": "google"`.

## Choosing a method

Press **Ctrl+Super+↑**. The screen dims and asks; use **← →** and **Enter**, or click.
**Esc** cancels. The method you used last is already highlighted.

![Choosing a method](images/choose-method.png)

## Reading Frame

![Reading Frame](images/reading-frame.png)

1. Choose **Reading Frame** and drag a rectangle, like an area screenshot.
2. Drag the frame by its tab onto the text. While it is unlocked, drag an edge or
   corner to resize it, like a folder window.
3. Hold still: after about half a second the translation appears under the frame.
   Clicks and scrolling inside the frame go to the document underneath.

On the tab: the **padlock** locks the size (the border then moves the frame instead),
the **switch** pauses translating, and **×** closes the frame.

- Nothing is sent while the frame, or the text under it, is moving, and the same
  text is not sent twice in a row.
- The text is read on your computer by [Tesseract](https://github.com/tesseract-ocr/tesseract);
  only the text goes to the translation engine, never the picture, and nothing is saved.
- Put the frame around whole lines and one column. Equations and text over photos
  are often misread; if it is too unsure, it says so instead of translating.

## Mouse selection

- Select a word, sentence or paragraph **with the mouse** and release.
- Close the popup: **Esc**, click anywhere else, click **×**, or select something new.
- **Copy** copies the translation; you can also select text inside the popup.
- Choose a method / turn off: **Ctrl+Super+↑ / ↓**, the Activities launchers, or
  `python3 selection_translate.py --on | --off`. A notification confirms.
- Settings (engine, key, languages): **Ctrl+Super+→** or
  `python3 selection_translate.py --settings`.

## Configuration

`~/.config/selection-translate/config.json`:

| Key | Meaning | Default |
|---|---|---|
| `engine` | `"deepl"` or `"google"` | `"google"` |
| `deepl_key` | your DeepL API key | — |
| `ignore_apps` | apps where selections are ignored (matched against the window's class name, e.g. `firefox`, `code`); browser checkboxes in the settings window edit this list | `[]` |
| `my_language` | language every selection is translated into | `"tr"` |
| `second_language` | target when the text is already in `my_language` | `"en"` |

## Troubleshooting

Run it in a terminal with a log:

```bash
pkill -f selection_translate.py; python3 selection_translate.py --debug
```

## Uninstall

```bash
./uninstall.sh
```

Your config in `~/.config/selection-translate/` is left in place.

## Development

```bash
python3 -m pytest -q
```

| File | Role |
|---|---|
| `selection_translate.py` | GTK app: turns one method on at a time; mouse selection and its popup |
| `chooser.py` | the dimmed "which method?" screen, and drawing the frame's rectangle |
| `frame_window.py` | the Reading Frame: border, tab, translation panel |
| `frame_logic.py` | frame rules: resizing, staying on the screen, noticing movement |
| `ocr.py` | picture → text with Tesseract |
| `engines.py` | DeepL / Google calls and the two-language direction |
| `textclean.py` | PDF text clean-up and "worth translating?" filter |
| `placement.py` | popup size and position |
| `input_rules.py` | mouse-vs-keyboard, selection bounds, ignored apps |
| `languages.py` | language list (live from DeepL or built-in) and saving the choice |
| `settings_window.py` | the settings window (Ctrl+Super+→): engine, key, languages |

## License

MIT
