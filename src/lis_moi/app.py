"""Lis-moi main window (PySide6). All user-facing text is in French."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPalette,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStyleFactory,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import __version__, paths
from .cleaning import clean_text
from .correction import AUTO, BUNDLED, DISABLED, Corrector, create_engine
from .correction.health import Health, diagnose
from .correction_ui import CorrectionPanel, NoticeDialog, ReviewDialog, notices_to_show
from .dialogue import parse_dialogue
from .extract import SUPPORTED, ExtractError, extract
from .pipeline import MODE_DIALOGUE, MODE_NARRATOR, Synthesizer, Utterance, build_utterances
from .player import PlaybackError, StreamPlayer
from .tts import PREVIEW_TEXT, VoiceRegistry

# ------------------------------------------------------------------ design tokens
PAPER = "#F5F7FA"  # window background
PAGE = "#FFFFFF"  # reading surface
INK = "#1F2A37"  # text
MUTED = "#677489"  # secondary text
LINE = "#D9E0E8"  # borders
ACCENT = "#1E4D5C"  # primary actions (deep ink-teal)
ACCENT_HOVER = "#163B47"
MARKER = "#FFE27A"  # the spoken-sentence highlight

STYLE = f"""
QMainWindow, QWidget#root {{ background: {PAPER}; }}
QWidget {{ color: {INK}; font-size: 13px; }}
QLabel#hint {{ color: {MUTED}; }}
QLabel#sectionTitle {{ font-size: 13px; font-weight: 600; color: {INK}; margin-top: 6px; }}
QFrame#dropZone {{
    background: {PAGE}; border: 1.5px dashed #AEBBC9; border-radius: 10px;
}}
QFrame#dropZone[hover="true"] {{ border-color: {ACCENT}; background: #EEF5F7; }}
QPlainTextEdit#page {{
    background: {PAGE}; border: 1px solid {LINE}; border-radius: 10px;
    padding: 18px 22px; selection-background-color: #CFE3EA; selection-color: {INK};
}}
QPlainTextEdit#page[readOnly="true"] {{ background: #FCFCFD; }}
QPlainTextEdit#page[hover="true"] {{ border: 1.5px dashed {ACCENT}; background: #F4F9FA; }}
QFrame#sidebar {{ background: {PAGE}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#transport {{ background: {PAGE}; border-top: 1px solid {LINE}; }}
QPushButton {{
    background: {PAGE}; border: 1px solid {LINE}; border-radius: 7px; padding: 6px 12px;
}}
QPushButton:hover {{ border-color: #AEBBC9; background: #F0F3F7; }}
QPushButton:disabled {{ color: #A9B3C0; background: #F4F6F8; }}
QPushButton#primary {{
    background: {ACCENT}; color: white; border: none; border-radius: 9px;
    padding: 9px 26px; font-size: 15px; font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #9FB3BA; color: #EEF2F4; }}
QPushButton#preview {{ padding: 4px 9px; border-radius: 6px; }}
QComboBox {{ padding: 4px 8px; border: 1px solid {LINE}; border-radius: 6px; background: {PAGE}; }}
QRadioButton {{ spacing: 8px; padding: 2px 0; }}
QCheckBox {{ spacing: 8px; padding: 2px 0; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border: 1.5px solid #9AA8B8; border-radius: 4px; background: {PAGE};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {PAGE}; border: 2px solid {ACCENT}; width: 14px; height: 14px;
    margin: -7px 0; border-radius: 9px;
}}
QStatusBar {{ color: {MUTED}; }}
"""

PREVIEW_ICON = "▶︎ Écouter"
FILE_FILTER = "Documents (*" + " *".join(sorted(SUPPORTED)) + ")"


def fmt_speed(v: float) -> str:
    return f"{v:.2f}".replace(".", ",") + " ×"


def qt_pos(text: str, i: int) -> int:
    """Python index -> Qt (UTF-16) position."""
    if all(ord(c) < 0x10000 for c in text[:i]):
        return i
    return len(text[:i].encode("utf-16-le")) // 2


class Bridge(QObject):
    """Signals emitted from worker threads, delivered on the GUI thread."""

    extracted = Signal(str, object)  # filename, ExtractResult
    extract_failed = Signal(str)
    extract_progress = Signal(int, int)
    synth_failed = Signal(str)
    render_progress = Signal(int, int)
    render_done = Signal(bool, str, str)  # ok, path, error
    voices_ready = Signal()
    ai_status = Signal(object, bool)  # Health, whether this is the start-up check
    correct_progress = Signal(int, int)
    correct_done = Signal(object, str, str)  # CorrectionResult or None, original text, error


def dropped_file(mime) -> str | None:
    """The file a drag brings: a file from the Finder, or a picture dragged from Photos,
    Preview or a web page (image data only), saved as a PNG to read it like a photo."""
    files = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
    if files:
        return files[0]
    if mime.hasImage():
        image = mime.imageData()
        if image is not None and not image.isNull():
            folder = Path(tempfile.gettempdir()) / "lis-moi"
            folder.mkdir(exist_ok=True)
            path = folder / "Image déposée.png"
            if image.save(str(path), "PNG"):
                return str(path)
    return None


def _brings_file(mime) -> bool:
    return any(u.isLocalFile() for u in mime.urls()) or mime.hasImage()


def _set_hover(widget, on: bool) -> None:
    widget.setProperty("hover", "true" if on else "false")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class DropZone(QFrame):
    fileDropped = Signal(str)
    openClicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 12, 12, 12)
        text = QLabel(
            "<b>Glissez un fichier ou une photo ici, ou dans la zone de texte</b><br>"
            f"<span style='color:{MUTED}'>PDF, photo, Word, RTF ou texte. "
            "Vous pouvez aussi coller votre texte directement ci-dessous.</span>"
        )
        text.setWordWrap(True)
        lay.addWidget(text, 1)
        btn = QPushButton("Ouvrir un fichier")
        btn.clicked.connect(self.openClicked)
        lay.addWidget(btn)

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if _brings_file(e.mimeData()):
            e.acceptProposedAction()
            _set_hover(self, True)

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        _set_hover(self, False)

    def dropEvent(self, e) -> None:  # noqa: N802
        _set_hover(self, False)
        path = dropped_file(e.mimeData())
        if path:
            e.acceptProposedAction()
            self.fileDropped.emit(path)


class PageEdit(QPlainTextEdit):
    """The reading surface. A file or a photo dropped on it is opened (like the drop zone);
    dropped text is inserted as usual."""

    fileDropped = Signal(str)

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if _brings_file(e.mimeData()):
            e.acceptProposedAction()
            _set_hover(self, True)
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e) -> None:  # noqa: N802
        if _brings_file(e.mimeData()):
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        _set_hover(self, False)
        super().dragLeaveEvent(e)

    def dropEvent(self, e) -> None:  # noqa: N802
        _set_hover(self, False)
        path = dropped_file(e.mimeData()) if _brings_file(e.mimeData()) else None
        if path:
            e.acceptProposedAction()
            self.fileDropped.emit(path)
        else:
            super().dropEvent(e)


class VoicePicker(QWidget):
    """A voice combobox with a preview button."""

    previewRequested = Signal(str)
    changed = Signal()

    def __init__(self, registry: VoiceRegistry, selected: str | None) -> None:
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox()
        for v in registry.voices:
            self.combo.addItem(v.label, v.id)
        if selected:
            self.set_voice(selected)
        self.combo.currentIndexChanged.connect(self.changed)
        self.combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.combo, 1)
        btn = QPushButton(PREVIEW_ICON)
        btn.setObjectName("preview")
        btn.setToolTip("Écouter un court extrait avec cette voix")
        btn.clicked.connect(lambda: self.previewRequested.emit(self.voice()))
        lay.addWidget(btn)

    def voice(self) -> str:
        return self.combo.currentData()

    def set_voice(self, vid: str) -> None:
        i = self.combo.findData(vid)
        if i >= 0:
            self.combo.setCurrentIndex(i)


class MainWindow(QMainWindow):
    def __init__(self, registry: VoiceRegistry) -> None:
        super().__init__()
        self.registry = registry
        self.synth = Synthesizer(registry)
        self.bridge = Bridge()
        self.player: StreamPlayer | None = None
        self.stop_event: threading.Event | None = None
        self.utterances: list[Utterance] = []
        self.play_text = ""
        self.preview_mode = False
        self.last_index = -1
        self.current_file: Path | None = None
        self.speaker_voices: dict[str, str] = {}
        self.speaker_pickers: dict[str, VoicePicker] = {}
        self.render_stop: threading.Event | None = None
        self.progress: QProgressDialog | None = None
        self.correct_stop: threading.Event | None = None
        self.ai_engine_key: str | None = None
        self.ai_health: Health | None = None
        self.ai_checking = False
        self._pending_correction: tuple[str, str] | None = None
        self._recheck_on_activate = False
        self._engines: dict = {}
        self._engines_lock = threading.Lock()

        self.setWindowTitle("Lis-moi")
        self.resize(1100, 740)
        self.setMinimumSize(820, 560)
        self._build_ui()
        self._connect()
        self._refresh_speakers()
        self._update_buttons()

        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._tick)

        self.detect_timer = QTimer(self)
        self.detect_timer.setSingleShot(True)
        self.detect_timer.setInterval(500)
        self.detect_timer.timeout.connect(self._refresh_speakers)

        self.refresh_ai_status(startup=True)
        self.statusBar().showMessage("Préparation des voix…")
        QApplication.instance().applicationStateChanged.connect(self._on_app_state)
        threading.Thread(target=self._preload, daemon=True).start()

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(18, 18, 18, 14)
        body.setSpacing(16)
        outer.addLayout(body, 1)

        # Left: drop zone + page
        left = QVBoxLayout()
        left.setSpacing(12)
        self.drop = DropZone()
        left.addWidget(self.drop)

        self.page = PageEdit()
        self.page.setObjectName("page")
        self.page.setPlaceholderText(
            "Le texte à lire apparaîtra ici.\n\n"
            "Glissez ici un fichier ou une photo, ou tapez ou collez votre texte (⌘V), "
            "puis cliquez sur « Lire »."
        )
        from PySide6.QtGui import QFontDatabase

        family = next((f for f in ("Charter", "Georgia") if f in QFontDatabase.families()), "Times")
        font = QFont(family)
        font.setPointSize(17)
        self.page.setFont(font)
        self.page.document().setDocumentMargin(6)
        self.page.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        left.addWidget(self.page, 1)

        tools = QHBoxLayout()
        self.paste_btn = QPushButton("Coller le texte")
        self.paste_btn.setToolTip("Remplace le texte par celui du presse-papiers, nettoyé")
        self.clean_btn = QPushButton("Nettoyer le texte")
        self.clean_btn.setToolTip("Recolle les lignes coupées, enlève les numéros de page, etc.")
        self.clear_btn = QPushButton("Effacer")
        self.info = QLabel("")
        self.info.setObjectName("hint")
        tools.addWidget(self.paste_btn)
        tools.addWidget(self.clean_btn)
        tools.addWidget(self.clear_btn)
        tools.addStretch(1)
        tools.addWidget(self.info)
        left.addLayout(tools)
        body.addLayout(left, 1)

        # Right: sidebar with mode and voices
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(330)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(8)

        sl.addWidget(self._title("Mode de lecture"))
        self.mode_narrator = QRadioButton("Narrateur — une seule voix")
        self.mode_dialogue = QRadioButton("Dialogue — une voix par personnage")
        self.mode_narrator.setChecked(True)
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.mode_narrator)
        self.mode_group.addButton(self.mode_dialogue)
        sl.addWidget(self.mode_narrator)
        sl.addWidget(self.mode_dialogue)

        sl.addSpacing(6)
        self.narrator_title = self._title("Voix du narrateur")
        sl.addWidget(self.narrator_title)
        self.narrator_picker = VoicePicker(self.registry, self.registry.default_narrator())
        sl.addWidget(self.narrator_picker)

        sl.addSpacing(6)
        self.speakers_title = self._title("Personnages")
        sl.addWidget(self.speakers_title)
        self.speakers_hint = QLabel("")
        self.speakers_hint.setObjectName("hint")
        self.speakers_hint.setWordWrap(True)
        sl.addWidget(self.speakers_hint)
        self.speakers_box = QWidget()
        self.speakers_grid = QGridLayout(self.speakers_box)
        self.speakers_grid.setContentsMargins(0, 0, 0, 0)
        self.speakers_grid.setVerticalSpacing(8)
        scroll = QScrollArea()
        scroll.setWidget(self.speakers_box)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(f"QScrollArea, QScrollArea > QWidget > QWidget {{ background: {PAGE}; }}")
        self.speakers_scroll = scroll
        sl.addWidget(scroll, 100)
        sl.addStretch(1)  # keeps the sidebar packed at the top when the speakers list is hidden

        sl.addWidget(self._title("Mise en forme du dialogue"))
        self.ai_panel = CorrectionPanel()
        sl.addWidget(self.ai_panel)
        body.addWidget(side)

        # Bottom: transport bar
        bar = QFrame()
        bar.setObjectName("transport")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(18, 12, 18, 12)
        bl.setSpacing(10)
        self.play_btn = QPushButton("▶︎  Lire")
        self.play_btn.setObjectName("primary")
        self.play_btn.setMinimumWidth(130)
        self.pause_btn = QPushButton("Pause")
        self.stop_btn = QPushButton("Arrêter")
        bl.addWidget(self.play_btn)
        bl.addWidget(self.pause_btn)
        bl.addWidget(self.stop_btn)
        bl.addSpacing(24)
        bl.addWidget(QLabel("Vitesse"))
        self.speed = QSlider(Qt.Horizontal)
        self.speed.setRange(70, 150)
        self.speed.setSingleStep(5)
        self.speed.setPageStep(10)
        self.speed.setValue(100)
        self.speed.setFixedWidth(200)
        self.speed_label = QLabel(fmt_speed(1.0))
        self.speed_label.setMinimumWidth(52)
        bl.addWidget(self.speed)
        bl.addWidget(self.speed_label)
        bl.addStretch(1)
        self.save_btn = QPushButton("Enregistrer l'audio")
        bl.addWidget(self.save_btn)
        outer.addWidget(bar)

        # Menu shortcuts
        m = self.menuBar().addMenu("Fichier")
        for label, key, slot in (
            ("Ouvrir…", QKeySequence.Open, self.open_dialog),
            ("Enregistrer l'audio…", QKeySequence.Save, self.save_audio),
        ):
            a = QAction(label, self)
            a.setShortcut(key)
            a.triggered.connect(slot)
            m.addAction(a)
        lecture = self.menuBar().addMenu("Lecture")
        a = QAction("Lire / Pause", self)
        a.setShortcut(QKeySequence("Ctrl+Return"))
        a.triggered.connect(self.toggle_play)
        lecture.addAction(a)
        a = QAction("Arrêter", self)
        a.setShortcut(QKeySequence("Ctrl+."))
        a.triggered.connect(self.stop)
        lecture.addAction(a)

    def _title(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("sectionTitle")
        return lab

    def _connect(self) -> None:
        b = self.bridge
        b.extracted.connect(self._on_extracted)
        b.extract_failed.connect(self._on_extract_failed)
        b.extract_progress.connect(self._on_extract_progress)
        b.synth_failed.connect(self._on_synth_failed)
        b.render_progress.connect(self._on_render_progress)
        b.render_done.connect(self._on_render_done)
        b.voices_ready.connect(lambda: self.statusBar().showMessage("Prêt.", 4000))
        b.ai_status.connect(self._on_ai_status)
        b.correct_progress.connect(self._on_correct_progress)
        b.correct_done.connect(self._on_correct_done)
        self.ai_panel.settingsChanged.connect(lambda: self.refresh_ai_status())
        self.ai_panel.correctRequested.connect(lambda: self.start_correction(self.page.toPlainText()))
        self.drop.fileDropped.connect(self.load_file)
        self.drop.openClicked.connect(self.open_dialog)
        self.page.fileDropped.connect(self.load_file)
        self.page.textChanged.connect(self._on_text_changed)
        self.paste_btn.clicked.connect(self.paste_text)
        self.clean_btn.clicked.connect(self.clean_current)
        self.clear_btn.clicked.connect(lambda: self.page.setPlainText(""))
        self.mode_group.buttonToggled.connect(lambda *_: self._refresh_speakers())
        self.narrator_picker.previewRequested.connect(self.preview_voice)
        self.play_btn.clicked.connect(self.toggle_play)
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.stop_btn.clicked.connect(self.stop)
        self.speed.valueChanged.connect(lambda v: self.speed_label.setText(fmt_speed(v / 100)))
        self.speed.sliderReleased.connect(self._on_speed_committed)
        self.save_btn.clicked.connect(self.save_audio)

    # ------------------------------------------------------------------ helpers

    def mode(self) -> str:
        return MODE_DIALOGUE if self.mode_dialogue.isChecked() else MODE_NARRATOR

    def speed_value(self) -> float:
        return round(self.speed.value() / 5) * 5 / 100

    def is_playing(self) -> bool:
        return self.player is not None and not self.player.is_done

    def _error(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    def _preload(self) -> None:
        try:
            self.registry.preload()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        self.bridge.voices_ready.emit()

    def _update_buttons(self) -> None:
        playing = self.is_playing()
        has_text = bool(self.page.toPlainText().strip())
        paused = playing and self.player.paused
        self.play_btn.setText("▶︎  Reprendre" if paused else "▶︎  Lire")
        self.play_btn.setEnabled(has_text and (not playing or paused))
        self.pause_btn.setEnabled(playing and not paused)
        self.stop_btn.setEnabled(playing)
        self.save_btn.setEnabled(has_text and not playing)
        for w in (self.drop, self.paste_btn, self.clean_btn, self.clear_btn, self.mode_narrator, self.mode_dialogue, self.ai_panel):
            w.setEnabled(not playing)
        self.page.setReadOnly(playing)

    # ------------------------------------------------------------------ text input

    def open_dialog(self) -> None:
        start = str(self.current_file.parent if self.current_file else Path.home() / "Documents")
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un fichier", start, FILE_FILTER + ";;Tous les fichiers (*)")
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> None:
        if self.is_playing():
            self.stop()
        p = Path(path)
        self.current_file = p
        name = self._short_name(p.name)
        self._open_progress(f"Lecture de « {name} »…", None, 0, show_after=300, longest=self._reading_text(name, 999, 999))

        def work() -> None:
            try:
                r = extract(p, progress=lambda d, t: self.bridge.extract_progress.emit(d, t))
                self.bridge.extracted.emit(p.name, r)
            except ExtractError as e:
                self.bridge.extract_failed.emit(str(e))
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self.bridge.extract_failed.emit(f"Impossible de lire « {p.name} ».\nDétail : {e}")

        threading.Thread(target=work, daemon=True).start()

    PROGRESS_WIDTH = 460

    def _open_progress(
        self, text: str, cancel: str | None, maximum: int, show_after: int = 0, longest: str = ""
    ) -> QProgressDialog:
        """A progress window sized once, for its longest message (`longest`, e.g. the text shown
        later with "page 2 sur 3") and a bar with a percentage: on macOS it opens as a sheet
        that keeps its first size, so a message that grows later would be cut."""
        p = QProgressDialog(self)
        p.setWindowTitle("Lis-moi")
        label = QLabel()
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        inner = self.PROGRESS_WIDTH - 40  # the dialog's side margins
        heights = []
        for t in (text, longest or text):
            label.setText(t)
            heights.append(label.heightForWidth(inner))
        label.setMinimumHeight(max(heights))
        label.setText(text)
        p.setLabel(label)
        if cancel:
            p.setCancelButtonText(cancel)
        else:
            p.setCancelButton(None)
        p.setWindowModality(Qt.WindowModal)
        p.setMinimumDuration(show_after)
        p.setAutoReset(False)
        p.setAutoClose(False)
        p.setRange(0, 100)  # measure with the percentage shown, then set the real range
        p.setFixedSize(self.PROGRESS_WIDTH, p.sizeHint().height() + 8)
        p.setRange(0, maximum)
        p.setValue(0)
        self.progress = p
        return p

    @staticmethod
    def _reading_text(name: str, done: int, total: int) -> str:
        return (
            f"Lecture de « {name} » : page {done} sur {total}…\n"
            "Les pages scannées sont reconnues automatiquement, cela peut prendre un moment."
        )

    def _short_name(self, name: str, width: int = 200) -> str:
        """A long file name shortened in the middle, so it fits on the progress line."""
        return self.fontMetrics().elidedText(name, Qt.ElideMiddle, width)

    def _close_progress(self) -> None:
        if self.progress is not None:
            self.progress.reset()
            self.progress.deleteLater()
            self.progress = None

    def _on_extract_progress(self, done: int, total: int) -> None:
        # setValue() on a modal dialog processes events: the "done" signal may close it meanwhile.
        p = self.progress
        if p is not None:
            p.setLabelText(self._reading_text(self._short_name(self.current_file.name), done, total))
            p.setMaximum(total)
            p.setValue(done)

    def _on_extracted(self, name: str, result) -> None:
        self._close_progress()
        self.page.setPlainText(result.text)
        words = len(result.text.split())
        msg = f"« {name} » : {words} mots"
        if result.ocr_pages:
            msg += f", dont {result.ocr_pages} page(s) reconnue(s) par OCR — relisez le texte si besoin"
        self.statusBar().showMessage(msg + ".", 10000)
        if result.ocr_pages == 0 and result.pages == 0 and words == 0:
            self._error("Fichier vide", f"« {name} » ne contient pas de texte.")
            return
        # The AI gets the text with its original line breaks, to rebuild dialogue turns.
        self._auto_correct(result.raw_text or result.text, result.text)

    def _on_extract_failed(self, message: str) -> None:
        self._close_progress()
        self._error("Impossible d'ouvrir le fichier", message)

    def paste_text(self) -> None:
        text = QApplication.clipboard().text()
        if not text.strip():
            self._error("Presse-papiers vide", "Copiez d'abord un texte (⌘C), puis cliquez sur « Coller le texte ».")
            return
        self.page.setPlainText(clean_text(text))
        self.current_file = None
        self._auto_correct(clean_text(text, join_lines=False), self.page.toPlainText())

    def clean_current(self) -> None:
        text = self.page.toPlainText()
        if text.strip():
            self.page.setPlainText(clean_text(text))
            self.statusBar().showMessage("Texte nettoyé.", 3000)

    def _on_text_changed(self) -> None:
        text = self.page.toPlainText()
        words = len(text.split())
        self.info.setText(f"{words} mot{'s' if words > 1 else ''}" if words else "")
        if not self.page.isReadOnly():
            self.detect_timer.start()
            self._update_buttons()

    # ------------------------------------------------------------------ speakers

    def _refresh_speakers(self) -> None:
        dialogue = self.mode() == MODE_DIALOGUE
        self.speakers_title.setVisible(dialogue)
        self.speakers_hint.setVisible(dialogue)
        self.speakers_scroll.setVisible(dialogue)
        self.narrator_title.setText("Voix de la narration" if dialogue else "Voix du narrateur")
        if not dialogue:
            return
        speakers = parse_dialogue(self.page.toPlainText()).speakers

        for picker in self.speaker_pickers.values():
            self.speaker_voices_from(picker)
        while self.speakers_grid.count():
            item = self.speakers_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.speaker_pickers.clear()

        if not speakers:
            self.speakers_hint.setText(
                "Aucun dialogue détecté pour l'instant. Lignes reconnues : « Nom : texte », "
                "répliques commençant par un tiret (—) et paroles entre « guillemets »."
            )
            return
        self.speakers_hint.setText(
            f"{len(speakers)} personnage{'s' if len(speakers) > 1 else ''} détecté{'s' if len(speakers) > 1 else ''}. "
            "Choisissez une voix pour chacun ; le reste est lu par la narration."
        )
        narrator = self.narrator_picker.voice()
        pool = [v for v in self.registry.defaults.get("dialogue", []) if v in self.registry.ids() and v != narrator]
        pool = pool or self.registry.ids()
        for row, name in enumerate(speakers):
            default = self.speaker_voices.get(name) or pool[row % len(pool)]
            picker = VoicePicker(self.registry, default)
            picker.setProperty("speaker", name)
            picker.previewRequested.connect(self.preview_voice)
            picker.changed.connect(lambda p=picker: self.speaker_voices_from(p))
            label = QLabel(name)
            label.setStyleSheet("font-weight: 600;")
            self.speakers_grid.addWidget(label, row * 2, 0)
            self.speakers_grid.addWidget(picker, row * 2 + 1, 0)
            self.speaker_pickers[name] = picker
            self.speaker_voices[name] = picker.voice()
        self.speakers_grid.setRowStretch(len(speakers) * 2, 1)

    def speaker_voices_from(self, picker: VoicePicker) -> None:
        name = picker.property("speaker")
        if name:
            self.speaker_voices[name] = picker.voice()

    # ------------------------------------------------------------------ playback

    def toggle_play(self) -> None:
        if self.is_playing():
            if self.player.paused:
                self.player.resume()
                self._update_buttons()
            else:
                self.toggle_pause()
            return
        self.play()

    def toggle_pause(self) -> None:
        if not self.is_playing():
            return
        if self.player.paused:
            self.player.resume()
        else:
            self.player.pause()
            self.statusBar().showMessage("En pause.")
        self._update_buttons()

    def play(self, start_index: int = 0) -> None:
        text = self.page.toPlainText()
        if not text.strip():
            self._error("Rien à lire", "Ouvrez un fichier ou collez un texte avant de cliquer sur « Lire ».")
            return
        if not self.registry.voices:
            self._missing_voices()
            return
        utts = build_utterances(text, self.mode(), self.narrator_picker.voice(), dict(self.speaker_voices))
        if not utts:
            self._error("Rien à lire", "Le texte ne contient pas de phrases à lire.")
            return
        self.play_text = text
        self.preview_mode = False
        self._start(utts, start_index)

    def preview_voice(self, voice_id: str) -> None:
        if self.is_playing():
            self.stop()
        self.preview_mode = True
        self._start([Utterance(0, 0, PREVIEW_TEXT, voice_id, 0.2)], 0)

    def _start(self, utts: list[Utterance], start_index: int) -> None:
        self.utterances = utts
        self.last_index = -1
        self.stop_event = threading.Event()
        self.player = StreamPlayer(self.synth.sample_rate)
        try:
            self.player.start()
        except PlaybackError as e:
            self.player = None
            self._error("Sortie audio indisponible", str(e))
            return
        player, stop, speed = self.player, self.stop_event, self.speed_value()
        todo = utts[start_index:]

        def work() -> None:
            try:
                for i, audio in self.synth.iter_audio(todo, speed, stop):
                    player.feed(start_index + i, audio)
                player.end_of_input()
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                player.end_of_input()
                if not stop.is_set():
                    self.bridge.synth_failed.emit(str(e))

        threading.Thread(target=work, daemon=True).start()
        self.timer.start()
        self.statusBar().showMessage("Préparation de la lecture…" if not self.preview_mode else "Extrait de la voix…")
        self._update_buttons()

    def stop(self) -> None:
        if self.stop_event is not None:
            self.stop_event.set()
        if self.player is not None:
            self.player.stop()
        self._finish()

    def _finish(self) -> None:
        self.timer.stop()
        self.player = None
        self.page.setExtraSelections([])
        self._update_buttons()
        self.statusBar().showMessage("Lecture terminée.", 4000)

    def _tick(self) -> None:
        p = self.player
        if p is None:
            return
        if p.is_done:
            p.stop()
            self._finish()
            return
        idx = p.current_index
        if p.paused:
            return
        if p.buffering and idx < 0:
            return
        if idx != self.last_index and idx >= 0:
            self.last_index = idx
            if not self.preview_mode:
                self._highlight(self.utterances[idx])
                self.statusBar().showMessage(f"Lecture : phrase {idx + 1} sur {len(self.utterances)}")

    def _highlight(self, u: Utterance) -> None:
        text = self.play_text
        sel = QTextEdit.ExtraSelection()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(MARKER))
        fmt.setForeground(QColor(INK))
        sel.format = fmt
        cur = QTextCursor(self.page.document())
        cur.setPosition(qt_pos(text, u.start))
        cur.setPosition(qt_pos(text, u.end), QTextCursor.KeepAnchor)
        sel.cursor = cur
        self.page.setExtraSelections([sel])
        view = QTextCursor(self.page.document())
        view.setPosition(qt_pos(text, u.end))
        self.page.setTextCursor(view)
        self.page.ensureCursorVisible()

    def _on_speed_committed(self) -> None:
        # Restart from the current sentence so the new speed applies right away.
        if self.is_playing() and not self.preview_mode and not self.player.paused:
            idx = max(0, self.player.current_index)
            utts = self.utterances
            self.stop_event.set()
            self.player.stop()
            self.player = None
            self._start(utts, idx)

    def _on_synth_failed(self, message: str) -> None:
        self.stop()
        self._error(
            "La lecture a échoué",
            "Une erreur est survenue pendant la création de la voix.\n\n"
            f"Détail : {message}",
        )

    def _missing_voices(self) -> None:
        self._error(
            "Voix introuvables",
            "Les fichiers de voix sont absents. Réinstallez Lis-moi depuis le fichier .dmg.",
        )

    # ------------------------------------------------------------------ save

    def save_audio(self) -> None:
        if self.is_playing():
            return
        text = self.page.toPlainText()
        if not text.strip():
            self._error("Rien à enregistrer", "Ouvrez un fichier ou collez un texte d'abord.")
            return
        utts = build_utterances(text, self.mode(), self.narrator_picker.voice(), dict(self.speaker_voices))
        if not utts:
            self._error("Rien à enregistrer", "Le texte ne contient pas de phrases à lire.")
            return
        base = self.current_file.stem if self.current_file else "lecture"
        start_dir = Path.home() / "Music" if (Path.home() / "Music").exists() else Path.home()
        path, chosen = QFileDialog.getSaveFileName(
            self,
            "Enregistrer l'audio",
            str(start_dir / f"{base}.m4a"),
            "Audio M4A — compact, pour iPhone et Musique (*.m4a);;Audio WAV — non compressé (*.wav)",
        )
        if not path:
            return
        out = Path(path)
        want = ".wav" if "WAV" in chosen else ".m4a"
        if out.suffix.lower() not in (".wav", ".m4a"):
            out = out.with_suffix(want)

        self.render_stop = threading.Event()
        n = len(utts)
        longest = f"Création du fichier audio… phrase {n} sur {n}"
        self._open_progress("Création du fichier audio…", "Annuler", n, longest=longest).canceled.connect(self.render_stop.set)
        stop, speed = self.render_stop, self.speed_value()

        def work() -> None:
            try:
                ok = self.synth.render(
                    utts, speed, out, progress=lambda d, t: self.bridge.render_progress.emit(d, t), stop=stop
                )
                self.bridge.render_done.emit(ok, str(out), "")
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self.bridge.render_done.emit(False, str(out), str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_render_progress(self, done: int, total: int) -> None:
        p = self.progress
        if p is not None:
            p.setLabelText(f"Création du fichier audio… phrase {done} sur {total}")
            p.setValue(done)

    def _on_render_done(self, ok: bool, path: str, error: str) -> None:
        self._close_progress()
        if error:
            self._error(
                "Enregistrement impossible",
                f"Le fichier audio n'a pas pu être créé.\nVérifiez que le dossier est accessible en écriture.\n\nDétail : {error}",
            )
            return
        if not ok:
            self.statusBar().showMessage("Enregistrement annulé.", 4000)
            return
        box = QMessageBox(self)
        box.setWindowTitle("Audio enregistré")
        box.setText(f"Le fichier « {Path(path).name} » est prêt.")
        show = box.addButton("Afficher dans le Finder", QMessageBox.ActionRole)
        box.addButton("OK", QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is show:
            subprocess.run(["/usr/bin/open", "-R", path], check=False)

    # ------------------------------------------------------------------ AI dialogue formatting

    def refresh_ai_status(self, startup: bool = False) -> None:
        """Check what AI formatting needs, in the background. With the toggle on, the bundled
        model is really loaded (and kept), so a model that can't start is caught now and the
        first formatting is quicker. At start-up, problems are explained in a notice."""
        pref = self.ai_panel.preference()
        load = self.ai_panel.toggle.isChecked() and pref != DISABLED
        self.ai_checking = True
        self.ai_panel.status.setText("Vérification de la mise en forme IA…")
        self.ai_panel.button.setEnabled(False)

        def work() -> None:
            try:
                health = diagnose(pref, load_bundled=(lambda: self._engine(BUNDLED)) if load else None)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                health = Health(pref, None, f"Mise en forme IA indisponible ({e})")
            self.bridge.ai_status.emit(health, startup)

        threading.Thread(target=work, daemon=True).start()

    def _on_ai_status(self, health: Health, startup: bool) -> None:
        if health.preference != self.ai_panel.preference():
            return  # the setting changed meanwhile; a newer check is running
        self.ai_health = health
        self.ai_engine_key = health.engine
        self.ai_checking = False
        self.ai_panel.set_status(health.engine, health.status)
        if self._pending_correction is not None:
            text, shown = self._pending_correction
            self._pending_correction = None
            if health.engine and self.page.toPlainText() == shown:
                self.start_correction(text, shown=shown)
        if startup and self.ai_panel.toggle.isChecked():
            problems = notices_to_show(health, self.ai_panel.settings)
            if problems:
                # Shown once the window is on screen, without blocking it.
                QTimer.singleShot(400, lambda: self._show_notice(health, problems))

    def _show_notice(self, health: Health, problems) -> None:
        if self.progress is not None:  # a correction or export is running: wait for it
            QTimer.singleShot(1000, lambda: self._show_notice(health, problems))
            return
        dlg = NoticeDialog(health, problems, self.ai_panel.settings, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)

        def done(_result: int) -> None:
            if dlg.opened_settings:
                self._recheck_on_activate = True

        dlg.finished.connect(done)
        dlg.open()

    def _on_app_state(self, state) -> None:
        # Back from System Settings: check again, so the label shows the new engine.
        if state == Qt.ApplicationActive and self._recheck_on_activate:
            self._recheck_on_activate = False
            self.refresh_ai_status()

    def _auto_correct(self, text: str, shown: str) -> None:
        if not self.ai_panel.auto_enabled():
            return
        if self.ai_checking:
            self._pending_correction = (text, shown)  # starts when the check is done
            self.statusBar().showMessage("La mise en forme IA démarre dans un instant…", 5000)
        elif self.ai_engine_key:
            self.start_correction(text, shown=shown)

    def _engine(self, key: str):
        """Engines are created once (in a worker thread) and reused: loading takes seconds."""
        with self._engines_lock:
            if key not in self._engines:
                self._engines[key] = create_engine(key)
            return self._engines[key]

    def start_correction(self, text: str, shown: str | None = None) -> None:
        if not text.strip():
            self._error("Rien à mettre en forme", "Ouvrez un fichier ou collez un texte d'abord.")
            return
        key = self.ai_engine_key
        if key is None:
            self._error("Mise en forme IA indisponible", self.ai_panel.status.text())
            return
        if self.is_playing():
            self.stop()
        original = shown if shown is not None else text
        self.correct_stop = threading.Event()
        longest = "Mise en forme du dialogue… passage 999 sur 999"
        self._open_progress("Mise en forme du dialogue…", "Annuler", 0, longest=longest).canceled.connect(self.correct_stop.set)
        stop = self.correct_stop
        health = self.ai_health
        backup_key = (
            health.backup
            if health is not None and health.engine == key and self.ai_panel.preference() == AUTO
            else None
        )

        def work() -> None:
            try:
                engine = self._engine(key)
                backup = (lambda: self._engine(backup_key)) if backup_key else None
                corrector = Corrector(engine, backup=backup)
                result = corrector.correct(
                    text, progress=lambda d, t: self.bridge.correct_progress.emit(d, t), stop=stop
                )
                self.bridge.correct_done.emit(result, original, "")
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self.bridge.correct_done.emit(None, original, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _on_correct_progress(self, done: int, total: int) -> None:
        p = self.progress
        if p is not None:
            p.setLabelText(f"Mise en forme du dialogue… passage {done} sur {total}")
            p.setMaximum(total)
            p.setValue(done)

    def _on_correct_done(self, result, original: str, error: str) -> None:
        self._close_progress()
        if error or result is None:
            self._error(
                "Mise en forme impossible",
                "La mise en forme IA n'a pas pu se faire. Le texte reste tel qu'il a été extrait.\n\n"
                f"Détail : {error}",
            )
            return
        if result.cancelled and not any(c.accepted for c in result.chunks):
            self.statusBar().showMessage("Mise en forme annulée.", 4000)
            return
        if self.page.toPlainText() != original:
            return  # the user changed the text meanwhile: keep their version
        dlg = ReviewDialog(original, result, self)
        dlg.finished.connect(lambda code: self._review_done(dlg, code, original))
        dlg.open()

    def _review_done(self, dlg: ReviewDialog, code: int, original: str) -> None:
        text = dlg.formatted_text()
        dlg.deleteLater()
        if code != QDialog.Accepted:
            self.statusBar().showMessage("Texte d'origine gardé.", 4000)
            return
        if self.page.toPlainText() != original:
            return  # changed in the meantime
        # One edit in the page, so ⌘Z brings the original back.
        cur = QTextCursor(self.page.document())
        cur.select(QTextCursor.Document)
        cur.insertText(text)
        self.page.moveCursor(QTextCursor.Start)
        if parse_dialogue(text).speakers:
            self.mode_dialogue.setChecked(True)  # voices are given to the names found
        self._refresh_speakers()
        self.statusBar().showMessage("Mise en forme acceptée : vous pouvez encore modifier le texte (⌘Z pour revenir).", 6000)

    def closeEvent(self, e) -> None:  # noqa: N802
        if self.correct_stop is not None:
            self.correct_stop.set()
        if self.stop_event is not None:
            self.stop_event.set()
        if self.render_stop is not None:
            self.render_stop.set()
        if self.player is not None:
            self.player.stop()
        super().closeEvent(e)


def _light_palette() -> QPalette:
    pal = QPalette()
    for role, color in (
        (QPalette.Window, PAPER),
        (QPalette.WindowText, INK),
        (QPalette.Base, PAGE),
        (QPalette.AlternateBase, PAPER),
        (QPalette.Text, INK),
        (QPalette.Button, PAGE),
        (QPalette.ButtonText, INK),
        (QPalette.Highlight, "#CFE3EA"),
        (QPalette.HighlightedText, INK),
        (QPalette.ToolTipBase, PAGE),
        (QPalette.ToolTipText, INK),
        (QPalette.PlaceholderText, "#9AA5B4"),
    ):
        pal.setColor(role, QColor(color))
    return pal


class LisMoiApp(QApplication):
    """Forwards Finder "Open with" / Dock drops (QFileOpenEvent) to the window."""

    def __init__(self, argv) -> None:
        super().__init__(argv)
        self.window: MainWindow | None = None
        self.pending: str | None = None

    def event(self, e) -> bool:
        from PySide6.QtCore import QEvent

        if e.type() == QEvent.FileOpen:
            path = e.file()
            if self.window is not None:
                self.window.load_file(path)
            else:
                self.pending = path
            return True
        return super().event(e)


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "--selftest":
        from .selftest import run

        return run(Path(sys.argv[2]), Path(sys.argv[3]))
    os.environ.setdefault("QT_MAC_WANTS_LAYER", "1")
    app = LisMoiApp(sys.argv)
    app.setApplicationName("Lis-moi")
    app.setApplicationDisplayName("Lis-moi")
    app.setApplicationVersion(__version__)
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_light_palette())
    app.setStyleSheet(STYLE)
    icon = paths.resource("icon.png")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    registry = VoiceRegistry()
    win = MainWindow(registry)
    app.window = win
    win.show()
    if app.pending:
        win.load_file(app.pending)
    if not registry.voices:
        win._missing_voices()

    # Open a file passed on the command line (useful for testing).
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args and Path(args[0]).exists():
        win.load_file(args[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
