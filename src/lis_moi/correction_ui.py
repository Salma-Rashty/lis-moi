"""Qt pieces for AI dialogue formatting: the sidebar panel, the banner shown over the text
after formatting, and the start-up notice when something the AI needs is missing."""

from __future__ import annotations

from html import escape as _escape

from PySide6.QtCore import QSettings, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .correction import AUTO, CHOICES, DISABLED, CorrectionResult
from .correction.health import Health, Problem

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
            "« Nom : texte », le récit au narrateur, sans numéros de page ni symboles parasites. "
            "Les mots ne sont pas modifiés. Tout se fait sur ce Mac, sans Internet."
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
        self.button.setToolTip("Met le texte affiché en forme de dialogue, une réplique par ligne")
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


class ResultBanner(QFrame):
    """Shown above the text after AI formatting: what was done, and a way back."""

    restoreRequested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("aiBanner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 8, 8)
        lay.setSpacing(10)
        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        lay.addWidget(self.label, 1)
        self.restore = QPushButton("Revenir au texte d'origine")
        self.restore.setToolTip("Remet le texte tel qu'il était avant la mise en forme (⌘Z aussi)")
        self.restore.clicked.connect(self.restoreRequested)
        lay.addWidget(self.restore)
        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("flat")
        self.close_btn.setFixedWidth(30)
        self.close_btn.setToolTip("Masquer")
        self.close_btn.clicked.connect(self.hide)
        lay.addWidget(self.close_btn)
        self.hide()

    def show_result(self, result: CorrectionResult) -> None:
        people = result.speakers
        if people:
            who = ", ".join(escape(p) for p in people)
            head = f"<b>✨ Dialogue mis en forme</b> : {len(people)} personnage{'s' if len(people) > 1 else ''} ({who})."
        else:
            head = "<b>✨ Texte mis en forme</b> : aucun dialogue trouvé, tout sera lu par le narrateur."
        notes = ["Relisez et corrigez si besoin : changez un nom avant « : » pour changer de voix."]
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
        self.label.setText(head + "<br>" + "<br>".join(notes))
        self.show()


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
