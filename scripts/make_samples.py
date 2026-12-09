#!/usr/bin/env python3
"""Generate the sample files in samples/ (PDF and image) with Qt. Run with:

    uv run python scripts/make_samples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"

HEADER = "Contes du mercredi — Lis-moi"

# Page 1 and 2 are real text (wrapped by hand, with a hyphenated line break);
# page 3 is an image only, to exercise the OCR fallback.
PAGE1 = """Le petit jardin

Chaque matin, la vieille dame descendait dans son jardin pour arroser les
tomates et parler aux oiseaux. Les voisins la trouvaient un peu étrange, mais
elle s'en moquait bien : les oiseaux, eux, lui répondaient toujours avec beau-
coup de gentillesse.

Un jour, un jeune garçon passa la tête par-dessus la haie.

— Bonjour, madame ! Qu'est-ce que vous faites ?
— Je discute avec les mésanges, répondit-elle. Elles connaissent toutes les
nouvelles du quartier."""

PAGE2 = """Le garçon éclata de rire, puis il vint s'asseoir sur le muret. Ils parlèrent
longtemps, du temps qu'il ferait demain et des fraises qui commençaient à
rougir.

— Je pourrai revenir ? demanda-t-il.
— Bien sûr. Le jardin est ouvert à ceux qui savent écouter."""

PAGE3_SCANNED = """Le soir venu, la vieille dame
rentra chez elle, heureuse.
Elle avait enfin trouvé
quelqu'un avec qui partager
son jardin."""

IMAGE_TEXT = """Avis aux habitants

La bibliothèque municipale sera
fermée le lundi 3 mars pour
travaux. Les livres empruntés
peuvent être rendus à la mairie.

Merci de votre compréhension !"""


def text_image(text: str, width: int, height: int, point: int) -> QImage:
    img = QImage(width, height, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setPen(QColor("#111111"))
    p.setFont(QFont("Helvetica", point))
    p.drawText(QRectF(80, 80, width - 160, height - 160), Qt.AlignLeft | Qt.AlignTop, text)
    p.end()
    return img


def make_pdf(path: Path) -> None:
    w = QPdfWriter(str(path))
    w.setPageSize(QPageSize(QPageSize.A4))
    w.setPageMargins(QMarginsF(20, 20, 20, 20), QPageLayout.Millimeter)
    w.setResolution(72)
    w.setTitle("Exemple Lis-moi")
    p = QPainter(w)
    page_rect = w.pageLayout().paintRectPixels(72)
    body = QRectF(0, 50, page_rect.width(), page_rect.height() - 100)

    def header_footer(n: int) -> None:
        p.setFont(QFont("Helvetica", 9))
        p.drawText(QRectF(0, 0, page_rect.width(), 20), Qt.AlignCenter, HEADER)
        p.drawText(QRectF(0, page_rect.height() - 20, page_rect.width(), 20), Qt.AlignCenter, str(n))

    for n, text in enumerate([PAGE1, PAGE2], start=1):
        if n > 1:
            w.newPage()
        header_footer(n)
        p.setFont(QFont("Times New Roman", 13))
        p.drawText(body, Qt.AlignLeft | Qt.AlignTop, text)

    w.newPage()  # scanned page: only an image, no text layer
    img = text_image(PAGE3_SCANNED, 1400, 900, 44)
    p.drawImage(QRectF(0, 50, page_rect.width(), page_rect.width() * 900 / 1400), img)
    p.end()


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
    SAMPLES.mkdir(exist_ok=True)
    make_pdf(SAMPLES / "conte.pdf")
    text_image(IMAGE_TEXT, 1600, 1100, 46).save(str(SAMPLES / "affiche.png"))
    print("Wrote samples/conte.pdf and samples/affiche.png")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
