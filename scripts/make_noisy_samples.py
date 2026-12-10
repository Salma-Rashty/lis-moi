#!/usr/bin/env python3
"""Generate the noisy samples used to evaluate AI correction (samples/noisy/):

* boulangerie.jpg   - a degraded "phone photo" of a printed French dialogue page (real OCR errors)
* train_de_nuit.pdf - a PDF whose text layer is messy: OCR typos, missing accents,
                      hyphenation, dialogue turns run together, headers and page numbers
* pharmacie.jpg     - a small screenshot of a chat-style lesson: a column of names, an audio
                      icon before each reply, replies wrapped on several lines

The clean reference texts are in samples/noisy/expected/.

    uv run python scripts/make_noisy_samples.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

ROOT = Path(__file__).resolve().parent.parent
NOISY = ROOT / "samples" / "noisy"

# Printed page for the photo: same content as expected/boulangerie.txt, but set as a book page
# (justified-looking manual wraps, hyphenation) so OCR has to deal with real layout.
PHOTO_TEXT = """La boulangerie

Ce matin-là, Léa entra dans la boulangerie du vil-
lage. L'odeur du pain chaud flottait jusque dans la rue.

— Bonjour, madame Girard ! Il vous reste des croissants ?
— Bonjour, ma petite Léa. J'en ai gardé deux pour toi,
répondit la boulangère en souriant.
— Merci beaucoup ! Et une baguette bien cuite, s'il
vous plaît.
— Voilà. Ça fera trois euros quarante.

Léa compta ses pièces avec soin, puis sortit en serrant
le sac de papier contre elle."""

# Text layer of the messy PDF (what a bad OCR of a scanned book typically produces).
PDF_HEADER = "Recits de voyage"
PDF_PAGES = [
    "Le train de nuit\n\n"
    "Le train quitta la gare de Lyon a vingt-deux heu-\n"
    "res. Dans le compartiment, une vieiIle dame tricotait une echarpe rouge. - Vous allez loin? "
    "demanda Thomas. - Jusqu'a Nice. Mon fils m'attend la-bas.\n"
    "- Moi aussi, je descends a Nice! Quelle coincidence.",
    "- Alors nous ferons le voyage ensemble, dit-elIe avec un sourire.\n\n"
    "Le contr0leur passa verifier les biIlets, et le silence revint dans le wagon.",
]


def make_photo(path: Path) -> None:
    w, h = 1500, 1150
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor("#F4EFE3"))  # yellowish paper
    p = QPainter(img)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setPen(QColor("#2A2622"))
    p.setFont(QFont("Times New Roman", 30))
    p.drawText(QRectF(90, 80, w - 180, h - 160), Qt.AlignLeft | Qt.AlignTop, PHOTO_TEXT)
    p.end()

    buf = img.bits().tobytes() if hasattr(img.bits(), "tobytes") else bytes(img.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, img.bytesPerLine() // 4, 4)[:, :w, :3][:, :, ::-1]
    pil = Image.fromarray(arr.copy())

    rng = np.random.default_rng(7)
    # photo artefacts: small resolution, slight rotation, blur, uneven light, sensor noise, JPEG
    pil = pil.rotate(1.6, resample=Image.BICUBIC, expand=True, fillcolor=(90, 85, 80))
    pil = pil.resize((pil.width * 46 // 100, pil.height * 46 // 100), Image.BILINEAR)
    pil = pil.filter(ImageFilter.GaussianBlur(0.9))
    a = np.asarray(pil).astype(np.float32)
    yy, xx = np.mgrid[0 : a.shape[0], 0 : a.shape[1]]
    shade = 0.78 + 0.22 * (xx / a.shape[1]) * (1 - 0.4 * yy / a.shape[0])
    a = a * shade[..., None] + rng.normal(0, 9, a.shape)
    pil = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    out = io.BytesIO()
    pil.save(out, format="JPEG", quality=38)
    path.write_bytes(out.getvalue())


# Chat-style lesson page: (name, reply). The same name twice in a row is two bubbles.
CHAT_TITLE = "À la pharmacie"
CHAT = [
    ("Pharmacien", "Bonjour Madame, que puis-je faire pour vous ?"),
    ("Cliente", "Bonjour, j'ai mal à la gorge depuis deux jours. Je tousse beaucoup la nuit."),
    ("Pharmacien", "Avez-vous de la fièvre ? Prenez-vous déjà un médicament ?"),
    ("Cliente", "Non, pas de fièvre, et je ne prends rien."),
    ("Pharmacien", "Alors je vous conseille ces pastilles au miel. Prenez-en une toutes les trois heures."),
    ("Pharmacien", "Et buvez beaucoup d'eau chaude avec du citron."),
    ("Cliente", "D'accord. Combien je vous dois ?"),
    ("Pharmacien", "Six euros cinquante, s'il vous plaît."),
    ("Cliente", "Voilà. Merci beaucoup, bonne journée !"),
]


def make_chat(path: Path) -> None:
    w, name_w, icon_w, pad = 960, 250, 56, 24
    text_w = w - name_w - icon_w - 2 * pad
    body, bold = QFont("Helvetica", 30), QFont("Helvetica", 30, QFont.Bold)
    img = QImage(w, 2400, QImage.Format_RGB32)
    img.fill(QColor("#1A73C9"))
    p = QPainter(img)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor("white"))
    p.setFont(QFont("Helvetica", 40))
    p.drawText(QRectF(pad, 18, w, 60), Qt.AlignLeft, CHAT_TITLE)
    y = 100
    for name, reply in CHAT:
        p.setFont(body)
        box = p.boundingRect(QRectF(0, 0, text_w, 2000), Qt.TextWordWrap, reply)
        p.setFont(bold)
        p.setPen(QColor("white"))
        p.drawText(QRectF(pad, y, name_w - 10, 50), Qt.AlignRight | Qt.AlignTop, name)
        # an audio icon: a headphone drawn with two ear cups and a band
        p.setPen(QColor("white"))
        x0 = pad + name_w + 8
        p.drawArc(QRectF(x0, y + 6, 32, 30), 0, 180 * 16)
        p.fillRect(QRectF(x0 - 2, y + 20, 9, 16), QColor("white"))
        p.fillRect(QRectF(x0 + 25, y + 20, 9, 16), QColor("white"))
        p.setFont(body)
        p.drawText(QRectF(pad + name_w + icon_w, y, text_w, box.height()), Qt.TextWordWrap, reply)
        y += box.height() + 14
    p.end()
    img = img.copy(0, 0, w, int(y + 20))

    buf = img.bits().tobytes() if hasattr(img.bits(), "tobytes") else bytes(img.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :w, :3][:, :, ::-1]
    pil = Image.fromarray(arr.copy())
    # a phone screenshot shared a few times: small and compressed
    pil = pil.resize((pil.width // 4, pil.height // 4), Image.BILINEAR)
    out = io.BytesIO()
    pil.save(out, format="JPEG", quality=70)
    path.write_bytes(out.getvalue())


def make_pdf(path: Path) -> None:
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.A5))
    w.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Millimeter)
    w.setResolution(72)
    p = QPainter(w)
    rect = w.pageLayout().paintRectPixels(72)
    for n, text in enumerate(PDF_PAGES, start=1):
        if n > 1:
            w.newPage()
        p.setFont(QFont("Helvetica", 8))
        p.drawText(QRectF(0, 0, rect.width(), 14), Qt.AlignCenter, PDF_HEADER)
        p.drawText(QRectF(0, rect.height() - 14, rect.width(), 14), Qt.AlignCenter, str(n))
        p.setFont(QFont("Times New Roman", 11))
        p.drawText(QRectF(0, 30, rect.width(), rect.height() - 60), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, text)
    p.end()


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
    NOISY.mkdir(parents=True, exist_ok=True)
    make_photo(NOISY / "boulangerie.jpg")
    make_pdf(NOISY / "train_de_nuit.pdf")
    make_chat(NOISY / "pharmacie.jpg")
    print("Wrote samples/noisy/boulangerie.jpg, train_de_nuit.pdf and pharmacie.jpg")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
