"""Picture -> text, with Tesseract. The only file that knows which OCR is used."""
import io
import subprocess

import numpy as np
from PIL import Image, ImageOps

from textclean import clean_pdf_text

SCALE = 3        # enlarge first: Tesseract likes letters around 30 px high
PAD = 20         # white margin added around the picture, px
TIMEOUT = 20     # seconds

# our language codes -> Tesseract's (package tesseract-ocr-<code>, "_" written as "-")
CODES = dict(item.split("=") for item in (
    "af=afr ar=ara az=aze be=bel bg=bul bn=ben bs=bos ca=cat cs=ces cy=cym da=dan de=deu "
    "el=ell en=eng eo=epo es=spa et=est eu=eus fa=fas fi=fin fr=fra ga=gle gl=glg gu=guj "
    "he=heb hi=hin hr=hrv ht=hat hu=hun hy=hye id=ind is=isl it=ita ja=jpn jv=jav ka=kat "
    "kk=kaz ko=kor ky=kir la=lat lb=ltz lt=lit lv=lav mi=mri mk=mkd ml=mal mn=mon mr=mar "
    "ms=msa mt=mlt my=mya nb=nor ne=nep nl=nld oc=oci pa=pan pl=pol ps=pus pt=por qu=que "
    "ro=ron ru=rus sa=san sk=slk sl=slv sq=sqi sr=srp su=sun sv=swe sw=swa ta=tam te=tel "
    "tg=tgk th=tha tl=tgl tr=tur tt=tat uk=ukr ur=urd uz=uzb vi=vie yi=yid zh=chi_sim "
    "zh-hans=chi_sim zh-hant=chi_tra").split())


def tesseract_languages(mine: str, second: str, installed: set[str]) -> str:
    """Languages to look for, e.g. "eng+tur": English plus the user's, if installed."""
    wanted = ["eng"]
    for code in (mine.lower(), second.lower()):
        name = CODES.get(code) or CODES.get(code.split("-")[0])
        if name in installed and name not in wanted:
            wanted.append(name)
    return "+".join(wanted)


def installed_languages() -> set[str]:
    out = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True,
                         timeout=TIMEOUT)
    return set((out.stdout + out.stderr).splitlines()[1:])  # first line is a heading


def parse_tsv(tsv: str, height: int) -> tuple[str, float]:
    """Tesseract's table -> (text, average confidence 0-100).

    height: of the original picture. Lines cut through by its top or bottom edge
    are left out; half a line of letters only gives nonsense.
    """
    lines: dict[tuple, list[str]] = {}
    confidences = []
    top_edge, bottom_edge = PAD + SCALE, PAD + (height - 1) * SCALE
    for row in tsv.splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) < 12 or cells[0] != "5" or not cells[11].strip():
            continue                                   # level 5 = one word
        top, word_height = int(cells[7]), int(cells[9])
        if top <= top_edge or top + word_height >= bottom_edge:
            continue
        lines.setdefault(tuple(cells[2:5]), []).append(cells[11])
        confidences.append(float(cells[10]))
    text = clean_pdf_text("\n".join(" ".join(words) for words in lines.values()))
    return text, sum(confidences) / len(confidences) if confidences else 0.0


def read_picture(grey: np.ndarray, languages: str) -> tuple[str, float]:
    """Greyscale array (h, w) -> (text, average confidence 0-100)."""
    img = Image.fromarray(grey)
    if np.median(grey) < 128:                          # light text on dark: invert
        img = ImageOps.invert(img)
    img = ImageOps.autocontrast(img)
    img = img.resize((img.width * SCALE, img.height * SCALE), Image.LANCZOS)
    img = ImageOps.expand(img, border=PAD, fill=255)
    png = io.BytesIO()
    img.save(png, "PNG", dpi=(300, 300))
    # The picture goes in through a pipe: nothing from the screen touches the disk.
    out = subprocess.run(["tesseract", "stdin", "stdout", "-l", languages, "--psm", "6", "tsv"],
                         input=png.getvalue(), capture_output=True, timeout=TIMEOUT, check=True)
    return parse_tsv(out.stdout.decode("utf-8", "replace"), grey.shape[0])
