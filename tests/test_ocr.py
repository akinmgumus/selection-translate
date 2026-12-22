import shutil

import numpy as np
import pytest

import ocr
from ocr import parse_tsv, tesseract_languages

HEADER = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext\n"


def word(line, top, text, conf=90, height=30):
    return f"5\t1\t1\t1\t{line}\t1\t30\t{top}\t60\t{height}\t{conf}\t{text}\n"


def test_languages_are_english_plus_the_users_if_installed():
    assert tesseract_languages("tr", "en", {"eng", "tur", "osd"}) == "eng+tur"
    assert tesseract_languages("tr", "en", {"eng", "osd"}) == "eng"
    assert tesseract_languages("de", "en-gb", {"eng", "deu"}) == "eng+deu"
    assert tesseract_languages("zh-hant", "en-us", {"eng", "chi_sim", "chi_tra"}) == "eng+chi_tra"
    assert tesseract_languages("zh", "en-us", {"eng", "chi_sim", "chi_tra"}) == "eng+chi_sim"


def test_unknown_language_falls_back_to_english():
    assert tesseract_languages("xx", "yy", set()) == "eng"


def test_words_are_joined_and_confidence_averaged():
    tsv = HEADER + word(1, 60, "optimi-", 80) + word(2, 100, "zation", 90) + word(2, 100, "works", 100)
    assert parse_tsv(tsv, height=100) == ("optimization works", 90.0)


def test_lines_cut_by_the_top_or_bottom_are_dropped():
    bottom = ocr.PAD + 100 * ocr.SCALE
    tsv = (HEADER + word(1, ocr.PAD, "cut") + word(2, 100, "whole")
           + word(3, bottom - 30, "cut"))
    assert parse_tsv(tsv, height=100)[0] == "whole"


def test_nothing_read():
    assert parse_tsv(HEADER, height=100) == ("", 0.0)


def drawn(text, ink, paper):
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 15)
    except OSError:
        pytest.skip("no DejaVu font")
    img = Image.new("L", (520, 60), paper)
    ImageDraw.Draw(img).text((12, 20), text, fill=ink, font=font)
    return np.array(img)


@pytest.mark.skipif(not shutil.which("tesseract"), reason="needs Tesseract")
@pytest.mark.parametrize("ink, paper", [(20, 255), (220, 30)])
def test_reads_a_real_picture(ink, paper):
    text, confidence = ocr.read_picture(drawn("The agent learns from rewards.", ink, paper), "eng")
    assert text == "The agent learns from rewards."
    assert confidence > 80
    assert "eng" in ocr.installed_languages()
