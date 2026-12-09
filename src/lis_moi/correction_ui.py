"""Qt pieces for AI correction: the sidebar panel, the before/after review dialog and the
start-up notice when something the correction needs is missing."""

from __future__ import annotations

import difflib
import re

from html import escape as _escape

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .correction import AUTO, CHOICES, DISABLED, CorrectionResult
from .correction.health import Health, Problem

ADDED = "#CDEFD6"  # green: corrected / added text
REMOVED = "#F8D0CF"  # red: removed text (in the original)
KEPT = "#FCE3B6"  # orange: passage the guard refused, left as it was
MUTED = "#677489"


def _qt_pos(text: str, i: int) -> int:
    if all(ord(c) < 0x10000 for c in text[:i]):
        return i
    return len(text[:i].encode("utf-16-le")) // 2


def _tokens(text: str) -> list[str]:
    return re.findall(r"\s+|[^\W_]+|[^\w\s]|_", text)


def diff_ranges(a: str, b: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]], int]:
    """Character ranges removed from a and added in b (word-level diff), and the change count."""
    ta, tb = _tokens(a), _tokens(b)
    oa = [0]
    for t in ta:
        oa.append(oa[-1] + len(t))
    ob = [0]
    for t in tb:
        ob.append(ob[-1] + len(t))
    removed, added, changes = [], [], 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        # whitespace-only differences (line layout) are not worth a highlight
        if "".join(ta[i1:i2]).strip() == "" and "".join(tb[j1:j2]).strip() == "":
            continue
        changes += 1
        for (s, e), src, out in (((oa[i1], oa[i2]), a, removed), ((ob[j1], ob[j2]), b, added)):
            while s < e and src[s].isspace():
                s += 1
            while e > s and src[e - 1].isspace():
                e -= 1
            if e > s:
                out.append((s, e))
    return removed, added, changes


def _selections(edit, text: str, ranges: list[tuple[int, int]], color: str, strike: bool = False) -> list:
    out = []
    for s, e in ranges:
        sel = QTextEdit.ExtraSelection()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(color))
        fmt.setForeground(QColor("#1F2A37"))
        if strike:
            fmt.setFontStrikeOut(True)
        sel.format = fmt
        cur = QTextCursor(edit.document())
        cur.setPosition(_qt_pos(text, s))
        cur.setPosition(_qt_pos(text, e), QTextCursor.KeepAnchor)
        sel.cursor = cur
        out.append(sel)
    return out


class CorrectionPanel(QWidget):
    """Sidebar section: toggle, engine choice, status line and a "Corriger le texte" button."""

    correctRequested = Signal()
    settingsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("Lis-moi", "Lis-moi")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.toggle = QCheckBox("✨ Correction IA")
        self.toggle.setToolTip(
            "Corrige automatiquement le texte après l'ouverture d'un fichier : erreurs de reconnaissance, "
            "accents, ponctuation et mise en forme des dialogues. Tout se fait sur ce Mac, sans Internet."
        )
        self.toggle.setChecked(self.settings.value("ai/enabled", True, type=bool))
        lay.addWidget(self.toggle)

        row = QHBoxLayout()
        row.addWidget(QLabel("Moteur"))
        self.engine = QComboBox()
        for key, label in CHOICES:
            self.engine.addItem(label, key)
        i = self.engine.findData(self.settings.value("ai/engine", AUTO))
        self.engine.setCurrentIndex(max(0, i))
        row.addWidget(self.engine, 1)
        lay.addLayout(row)

        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        self.button = QPushButton("Corriger le texte")
        self.button.setToolTip("Corrige le texte affiché avec l'IA, puis montre les changements")
        lay.addWidget(self.button)

        self.toggle.toggled.connect(self._changed)
        self.engine.currentIndexChanged.connect(self._changed)
        self.button.clicked.connect(self.correctRequested)

    def _changed(self) -> None:
        self.settings.setValue("ai/enabled", self.toggle.isChecked())
        self.settings.setValue("ai/engine", self.engine.currentData())
        self.settingsChanged.emit()

    def preference(self) -> str:
        return self.engine.currentData()

    def auto_enabled(self) -> bool:
        return self.toggle.isChecked() and self.preference() != DISABLED

    def set_status(self, engine_key: str | None, message: str) -> None:
        self.status.setText(("Actif : " if engine_key else "") + message)
        self.button.setEnabled(engine_key is not None)


class DiffDialog(QDialog):
    """Before/after review. The corrected side is editable; returns the text to keep."""

    def __init__(self, original: str, result: CorrectionResult, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vérifier la correction")
        self.resize(1100, 700)
        self.original = original
        self.result = result
        self.kept_ranges_text = [c.corrected for c in result.rejected if c.corrected.strip()]

        lay = QVBoxLayout(self)
        removed, added, changes = diff_ranges(original, result.text)
        summary = f"<b>{changes} correction{'s' if changes != 1 else ''}</b> · moteur : {result.engine} · {result.seconds:.0f} s"
        if result.rejected:
            n = len(result.rejected)
            what = "1 passage a été laissé tel quel" if n == 1 else f"{n} passages ont été laissés tels quels"
            summary += (
                f"<br><span style='color:#9A5B00'>{what} par sécurité : "
                "la correction proposée changeait trop le texte.</span>"
            )
        if result.cancelled:
            summary += "<br>Correction interrompue : la fin du texte n'a pas été corrigée."
        head = QLabel(summary)
        head.setWordWrap(True)
        lay.addWidget(head)
        legend = QLabel(
            f"<span style='background:{ADDED}'>&nbsp;corrigé&nbsp;</span>&nbsp;&nbsp;"
            f"<span style='background:{REMOVED}'>&nbsp;retiré&nbsp;</span>&nbsp;&nbsp;"
            f"<span style='background:{KEPT}'>&nbsp;laissé tel quel&nbsp;</span>&nbsp;&nbsp;"
            f"<span style='color:{MUTED}'>Vous pouvez modifier le texte corrigé avant d'accepter.</span>"
        )
        lay.addWidget(legend)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("<b>Avant</b>"))
        self.before = QPlainTextEdit(original)
        self.before.setReadOnly(True)
        ll.addWidget(self.before)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("<b>Après</b> (modifiable)"))
        self.after = QPlainTextEdit(result.text)
        rl.addWidget(self.after)
        split.addWidget(left)
        split.addWidget(right)
        lay.addWidget(split, 1)
        font = QFont("Charter")
        font.setPointSize(15)
        for w in (self.before, self.after):
            w.setFont(font)
            w.setLineWrapMode(QPlainTextEdit.WidgetWidth)

        buttons = QDialogButtonBox()
        self.keep_btn = QPushButton("Garder l'original")
        self.accept_btn = QPushButton("Accepter")
        self.accept_btn.setObjectName("primary")
        self.accept_btn.setDefault(True)
        buttons.addButton(self.keep_btn, QDialogButtonBox.RejectRole)
        buttons.addButton(self.accept_btn, QDialogButtonBox.AcceptRole)
        self.keep_btn.clicked.connect(self.reject)
        self.accept_btn.clicked.connect(self.accept)
        lay.addWidget(buttons)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._highlight)
        self.after.textChanged.connect(self._timer.start)
        self._highlight(removed, added)

    def _highlight(self, removed=None, added=None) -> None:
        after = self.after.toPlainText()
        if removed is None:
            if len(after) > 200_000:  # very long texts: skip live re-highlighting
                return
            removed, added, _ = diff_ranges(self.original, after)
        kept = []
        for piece in self.kept_ranges_text:
            i = after.find(piece)
            if i >= 0:
                kept.append((i, i + len(piece)))
        self.before.setExtraSelections(_selections(self.before, self.original, removed, REMOVED, strike=True))
        self.after.setExtraSelections(
            _selections(self.after, after, kept, KEPT) + _selections(self.after, after, added, ADDED)
        )

    def corrected_text(self) -> str:
        return self.after.toPlainText()


# ---------------------------------------------------------------- start-up notice

HIDDEN_KEY = "ai/hidden_notices"


def hidden_notices(settings: QSettings) -> set[str]:
    raw = settings.value(HIDDEN_KEY, "")
    if isinstance(raw, (list, tuple)):
        raw = ",".join(raw)
    return {c for c in str(raw or "").split(",") if c}


def hide_notices(settings: QSettings, codes) -> None:
    settings.setValue(HIDDEN_KEY, ",".join(sorted(hidden_notices(settings) | set(codes))))


def notices_to_show(health: Health, settings: QSettings) -> list[Problem]:
    """Problems the user has not chosen to hide. A new kind of problem is shown even if an
    earlier one was hidden."""
    hidden = hidden_notices(settings)
    return [p for p in health.problems if p.code not in hidden]


def escape(text: str) -> str:
    return _escape(text, quote=False)  # Qt rich text doesn't decode &#x27;


class NoticeDialog(QDialog):
    """Explains what AI correction is missing, how to fix it, and what Lis-moi does meanwhile."""

    def __init__(self, health: Health, problems: list[Problem], settings: QSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.problems = problems
        self.setWindowTitle("Correction IA")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(12)

        for p in problems:
            title = QLabel(f"<b style='font-size:15px'>{escape(p.title)}</b>")
            title.setWordWrap(True)
            lay.addWidget(title)
            body = QLabel(escape(p.body))
            body.setWordWrap(True)
            body.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(body)
            if p.detail:
                detail = QLabel(f"Détail technique : {p.detail[:300]}")
                detail.setObjectName("hint")
                detail.setStyleSheet(f"color:{MUTED}; font-size:11px")
                detail.setWordWrap(True)
                detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
                lay.addWidget(detail)

        outcome = QLabel(escape(health.outcome))
        outcome.setWordWrap(True)
        outcome.setStyleSheet("background:#EEF4F7; border-radius:8px; padding:10px 12px")
        lay.addWidget(outcome)

        self.dont_show = QCheckBox("Ne plus afficher ce message")
        lay.addWidget(self.dont_show)

        # When there is a fix in System Settings, that is the main button (on the right, as on
        # macOS); otherwise "Continuer" is.
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.settings_url = next((p.settings_url for p in problems if p.settings_url), None)
        self.settings_btn = None
        self.ok_btn = QPushButton("Continuer")
        self.ok_btn.clicked.connect(self.accept)
        buttons.addWidget(self.ok_btn)
        main = self.ok_btn
        if self.settings_url:
            self.settings_btn = main = QPushButton("Ouvrir les Réglages")
            self.settings_btn.clicked.connect(self.open_settings)
            buttons.addWidget(self.settings_btn)
        main.setObjectName("primary")
        main.setDefault(True)
        lay.addLayout(buttons)
        (self.settings_btn or self.ok_btn).setFocus()
        self.opened_settings = False
        self.finished.connect(self._remember)

    def open_settings(self) -> None:
        if self.settings_url:
            QDesktopServices.openUrl(QUrl(self.settings_url))
            self.opened_settings = True
        self.accept()

    def _remember(self, _result: int) -> None:
        if self.dont_show.isChecked():
            hide_notices(self.settings, [p.code for p in self.problems])
