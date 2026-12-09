"""Extract text from files: .txt, .md, .docx, .rtf, .pdf (text layer + OCR fallback), images."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from .cleaning import clean_text

TEXT_EXT = {".txt", ".text"}
MD_EXT = {".md", ".markdown"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff", ".bmp", ".gif", ".webp"}
SUPPORTED = TEXT_EXT | MD_EXT | IMAGE_EXT | {".docx", ".rtf", ".pdf"}

MIN_PAGE_CHARS = 20  # below this, a PDF page is considered scanned
OCR_SCALE = 300 / 72  # render scanned pages at 300 dpi


class ExtractError(RuntimeError):
    """User-facing (French) error while reading a file."""


@dataclass
class ExtractResult:
    text: str  # cleaned with the rule-based pipeline (shown in the editor)
    raw_text: str = ""  # same cleaning but original line breaks kept (input for AI correction)
    ocr_pages: int = 0
    pages: int = 0
    warnings: list[str] = field(default_factory=list)


def extract(path: str | Path, progress=None) -> ExtractResult:
    """Read a file and return cleaned text. `progress(done, total)` is called for PDFs."""
    p = Path(path)
    if not p.exists():
        raise ExtractError(f"Le fichier « {p.name} » est introuvable.")
    ext = p.suffix.lower()
    if ext not in SUPPORTED:
        raise ExtractError(
            f"Le format « {ext or p.name} » n'est pas pris en charge.\n"
            "Formats acceptés : PDF, images (PNG, JPG, HEIC…), Word (.docx), RTF, texte (.txt, .md)."
        )
    try:
        if ext in TEXT_EXT:
            return _result(read_text_file(p))
        if ext in MD_EXT:
            return _result(strip_markdown(read_text_file(p)))
        if ext == ".docx":
            return _result(read_docx(p))
        if ext == ".rtf":
            return _result(read_rtf(p))
        if ext == ".pdf":
            return read_pdf(p, progress)
        return read_image(p)
    except ExtractError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ExtractError(f"Impossible de lire « {p.name} ».\nDétail : {e}") from e


def _result(text: str, **kw) -> ExtractResult:
    return ExtractResult(clean_text(text), raw_text=clean_text(text, join_lines=False), **kw)


def read_text_file(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def strip_markdown(md: str) -> str:
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    md = re.sub(r"`([^`]*)`", r"\1", md)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"^[ \t]{0,3}#{1,6}[ \t]*(.*?)[ \t]*#*[ \t]*$", r"\1", md, flags=re.M)
    md = re.sub(r"^[ \t]{0,3}>[ \t]?", "", md, flags=re.M)
    md = re.sub(r"^[ \t]*[*+][ \t]+", "", md, flags=re.M)
    md = re.sub(r"^[ \t]*(?:[-*_][ \t]*){3,}$", "", md, flags=re.M)
    md = re.sub(r"(\*\*|__)(.+?)\1", r"\2", md)
    md = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", md)
    md = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", md)
    md = re.sub(r"<[^>]+>", "", md)
    return md


def read_docx(p: Path) -> str:
    import docx

    d = docx.Document(str(p))
    parts = [para.text for para in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" ; ".join(dict.fromkeys(cells)))
    # One paragraph per Word paragraph.
    return "\n\n".join(t for t in parts if t.strip())


def read_rtf(p: Path) -> str:
    from striprtf.striprtf import rtf_to_text

    raw = p.read_bytes().decode("latin-1")
    return rtf_to_text(raw, encoding="cp1252", errors="ignore")


def read_pdf(p: Path, progress=None) -> ExtractResult:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(p))
    except pdfium.PdfiumError as e:
        if "password" in str(e).lower():
            raise ExtractError(f"« {p.name} » est protégé par un mot de passe.") from e
        raise ExtractError(f"« {p.name} » n'est pas un PDF valide ou il est endommagé.") from e

    pages: list[str] = []
    ocr_pages = 0
    warnings: list[str] = []
    n = len(pdf)
    try:
        for i in range(n):
            page = pdf[i]
            textpage = page.get_textpage()
            text = textpage.get_text_bounded() or ""
            textpage.close()
            if len(re.sub(r"\s", "", text)) < MIN_PAGE_CHARS:
                ocr_text = _ocr_pdf_page(page)
                if ocr_text.strip():
                    text = ocr_text
                    ocr_pages += 1
            page.close()
            pages.append(text)
            if progress:
                progress(i + 1, n)
    finally:
        pdf.close()

    result = ExtractResult(
        clean_text("", pages=pages),
        raw_text=clean_text("", pages=pages, join_lines=False),
        ocr_pages=ocr_pages,
        pages=n,
        warnings=warnings,
    )
    if not result.text:
        raise ExtractError(f"Aucun texte n'a été trouvé dans « {p.name} ».")
    return result


def _ocr_pdf_page(page) -> str:
    from .ocr import recognize

    bitmap = page.render(scale=OCR_SCALE, grayscale=True)
    img = bitmap.to_pil()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return recognize(data=buf.getvalue())


def read_image(p: Path) -> ExtractResult:
    from .ocr import recognize

    text = recognize(path=p)
    if not text.strip():
        raise ExtractError(
            f"Aucun texte n'a été reconnu dans l'image « {p.name} ».\n"
            "Essayez une photo plus nette, bien éclairée et prise de face."
        )
    return _result(text, ocr_pages=1, pages=1)
