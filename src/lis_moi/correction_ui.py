"""Qt pieces for AI dialogue formatting: the sidebar panel, the before/after review window,
and the start-up notice when something the AI needs is missing."""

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
from .correction.corrector import NO_AI
from .correction.health import Health, Problem

ADDED = "#CDEFD6"  # green: added (names before « : », line breaks are not highlighted)
REMOVED = "#F8D0CF"  # red: removed from the original (icons, page numbers, symbols)
MUTED = "#677489"


class CorrectionPanel(QWidget):
    """Sidebar section: toggle, engine choice, status line and a "Mettre en dialogue" button."""

    correctRequested = Signal()
    settingsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings("Lis-moi", "Lis-moi")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self.toggle = QCheckBox("✨ Mise en forme IA")
        self.toggle.setToolTip(
            "Après l'ouverture d'un fichier, met le texte en forme de dialogue : une ligne par réplique, "
            "« Nom : texte ». Si le texte donne déjà les noms, ils sont simplement remis en forme ; "
            "sinon l'IA devine qui parle. Les mots ne sont pas modifiés. Tout se fait sur ce Mac, sans Internet."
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

        self.button = QPushButton("Mettre en dialogue")
        self.button.setToolTip("Met le texte affiché en forme de dialogue, puis montre l'avant et l'après")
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


def _qt_pos(text: str, i: int) -> int:
    """Python index → Qt (UTF-16) position."""
    if all(ord(c) < 0x10000 for c in text[:i]):
        return i
    return len(text[:i].encode("utf-16-le")) // 2


def _tokens(text: str) -> list[str]:
    return re.findall(r"\s+|[^\W_]+|[^\w\s]|_", text)


def diff_ranges(a: str, b: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]], int]:
    """Character ranges removed from a and added in b (word-level diff), and the change count.
    Changes of spacing and line breaks alone are not counted."""
    ta, tb = _tokens(a), _tokens(b)
    oa, ob = [0], [0]
    for t in ta:
        oa.append(oa[-1] + len(t))
    for t in tb:
        ob.append(ob[-1] + len(t))
    removed, added, changes = [], [], 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag == "equal" or ("".join(ta[i1:i2]).strip() == "" and "".join(tb[j1:j2]).strip() == ""):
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


def _selections(edit: QPlainTextEdit, text: str, ranges: list[tuple[int, int]], color: str, strike=False) -> list:
    out = []
    for s, e in ranges:
        sel = QTextEdit.ExtraSelection()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(color))
        fmt.setForeground(QColor("#1F2A37"))
        fmt.setFontStrikeOut(strike)
        sel.format = fmt
        cur = QTextCursor(edit.document())
        cur.setPosition(_qt_pos(text, s))
        cur.setPosition(_qt_pos(text, e), QTextCursor.KeepAnchor)
        sel.cursor = cur
        out.append(sel)
    return out


def summary(result: CorrectionResult) -> str:
    """What was done, as rich text for the top of the review window."""
    people = result.speakers
    if people:
        who = ", ".join(escape(p) for p in people)
        head = f"<b>{len(people)} personnage{'s' if len(people) > 1 else ''}</b> : {who}"
    else:
        head = "<b>Aucun dialogue trouvé</b> : tout sera lu par le narrateur"
    how = (
        "noms repris du texte, sans IA" if result.engine == NO_AI
        else f"qui parle : deviné par {escape(result.engine)}"
    )
    notes = [f"{head} · {how} · {result.seconds:.0f} s"]
    failed = [c for c in result.rejected if c.reason != "annulé"]
    if failed:
        n = len(failed)
        notes.append(
            f"<span style='color:#9A5B00'>{n} passage{'s' if n > 1 else ''} mis en forme sans l'IA "
            "(règles simples) : vérifiez qui parle.</span>"
        )
    if result.cancelled:
        notes.append("Mise en forme interrompue : la fin du texte a été découpée sans l'IA.")
    if result.removed:
        shown = ", ".join(f"« {escape(r)} »" for r in result.removed[:3])
        notes.append(f"Retiré : {shown}{'…' if len(result.removed) > 3 else ''}.")
    return "<br>".join(notes)


class ReviewDialog(QDialog):
    """Before/after. The formatted side can be edited (change a name before « : » to change
    its voice); Accepter puts it in the page, Garder l'original leaves the page as it was."""

    def __init__(self, original: str, result: CorrectionResult, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Vérifier la mise en forme")
        self.resize(1100, 700)
        self.original = original
        self.result = result

        lay = QVBoxLayout(self)
        head = QLabel(summary(result))
        head.setWordWrap(True)
        head.setTextFormat(Qt.RichText)
        lay.addWidget(head)
        lay.addWidget(QLabel(
            f"<span style='background:{ADDED}'>&nbsp;ajouté&nbsp;</span>&nbsp;&nbsp;"
            f"<span style='background:{REMOVED}'>&nbsp;retiré&nbsp;</span>&nbsp;&nbsp;"
            f"<span style='color:{MUTED}'>Les mots du texte ne sont pas modifiés. Vous pouvez retoucher "
            "le texte mis en forme avant d'accepter.</span>"
        ))

        split = QSplitter(Qt.Horizontal)
        self.before = QPlainTextEdit(original)
        self.before.setReadOnly(True)
        self.after = QPlainTextEdit(result.text)
        for title, edit in (("<b>Avant</b>", self.before), ("<b>Après</b> (modifiable)", self.after)):
            side = QWidget()
            sl = QVBoxLayout(side)
            sl.setContentsMargins(0, 0, 0, 0)
            sl.addWidget(QLabel(title))
            sl.addWidget(edit)
            split.addWidget(side)
            font = QFont("Charter")
            font.setPointSize(15)
            edit.setFont(font)
            edit.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        lay.addWidget(split, 1)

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
        self._highlight()

    def _highlight(self) -> None:
        after = self.after.toPlainText()
        if len(after) > 200_000:  # very long texts: no highlighting
            return
        removed, added, _ = diff_ranges(self.original, after)
        self.before.setExtraSelections(_selections(self.before, self.original, removed, REMOVED, strike=True))
        self.after.setExtraSelections(_selections(self.after, after, added, ADDED))

    def formatted_text(self) -> str:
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
    """Explains what AI formatting is missing, how to fix it, and what Lis-moi does meanwhile."""

    def __init__(self, health: Health, problems: list[Problem], settings: QSettings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.problems = problems
        self.setWindowTitle("Mise en forme IA")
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
