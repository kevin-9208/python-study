# -*- coding: utf-8 -*-
"""Text to PDF - a lightweight rich-text desktop editor built with PyQt6."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSignalBlocker, QRectF, QSizeF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QAbstractTextDocumentLayout,
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QKeySequence,
    QPageLayout,
    QPageSize,
    QPainter,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextListFormat,
)
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtGui import QDesktopServices


APP_NAME = "Text to PDF Converter"
PAGE_SIZES = {
    "A4": QPageSize.PageSizeId.A4,
    "Letter": QPageSize.PageSizeId.Letter,
    "Legal": QPageSize.PageSizeId.Legal,
    "A3": QPageSize.PageSizeId.A3,
    "A5": QPageSize.PageSizeId.A5,
}
PAGE_MM = {
    "A4": (210.0, 297.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "A3": (297.0, 420.0),
    "A5": (148.0, 210.0),
}


APP_STYLE = """
QMainWindow, QWidget#rootWidget { background: #f4f6f9; color: #263445; }
QFrame#topBar { background: #27374a; border: none; }
QLabel#brandTitle { color: #ffffff; font-size: 21px; font-weight: 700; }
QLabel#brandSub { color: #b8c2ce; font-size: 13px; }
QLabel#crumb { color: #64748b; font-size: 12px; font-weight: 600; }
QFrame#editorPanel, QFrame#settingsPanel { background: #ffffff; border: 1px solid #dfe5ec; border-radius: 12px; }
QFrame#toolbar { background: #fbfcfd; border: none; border-bottom: 1px solid #e8edf2; border-top-left-radius: 12px; border-top-right-radius: 12px; }
QFrame#statusBar { background: #fbfcfd; border: none; border-top: 1px solid #e8edf2; border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }
QTextEdit#editor { background: #ffffff; border: none; color: #334155; selection-background-color: #cfe2ff; padding: 24px 34px; font-size: 14px; }
QLabel#muted { color: #718096; font-size: 12px; }
QLabel#statText { color: #536273; font-size: 12px; }
QLabel#sectionTitle { color: #263445; font-size: 13px; font-weight: 700; }
QComboBox, QSpinBox, QLineEdit { background: #ffffff; border: 1px solid #d6dde6; border-radius: 7px; padding: 6px 9px; color: #263445; min-height: 22px; }
QComboBox:hover, QSpinBox:hover, QLineEdit:hover { border-color: #9aa9bb; }
QComboBox:focus, QSpinBox:focus, QLineEdit:focus { border: 1px solid #4e83d8; }
QComboBox::drop-down { border: none; width: 22px; }
QToolButton { background: transparent; color: #425166; border: 1px solid transparent; border-radius: 6px; padding: 6px 8px; min-width: 22px; min-height: 22px; font-size: 13px; }
QToolButton:hover { background: #edf2f7; border-color: #e0e6ee; }
QToolButton:checked { background: #e6efff; color: #1d5fbd; border-color: #d3e2ff; }
QPushButton { background: #ffffff; color: #35465b; border: 1px solid #d5dde6; border-radius: 8px; padding: 9px 14px; font-weight: 600; }
QPushButton:hover { background: #f7f9fc; border-color: #aab8c8; }
QPushButton:pressed { background: #eef2f7; }
QPushButton#primaryButton { background: #2869cf; color: #ffffff; border: 1px solid #2869cf; padding: 10px 20px; }
QPushButton#primaryButton:hover { background: #1f5dbd; border-color: #1f5dbd; }
QPushButton#dangerButton { color: #b64a4a; }
QCheckBox { color: #526174; spacing: 7px; }
QCheckBox::indicator { width: 15px; height: 15px; }
QFrame#separator { background: #e5eaf0; max-width: 1px; min-width: 1px; }
QLabel#privacyNote { color: #8290a0; font-size: 11px; }
"""


from PyQt6.QtWidgets import QTextEdit


class DropTextEdit(QTextEdit):
    fileDropped = pyqtSignal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt override
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt override
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() == ".txt":
                    self.fileDropped.emit(url.toLocalFile())
                    event.acceptProposedAction()
                    return
        super().dropEvent(event)


class TextToPDFWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1040, 760)
        self.resize(1380, 920)
        self._last_export_path: Optional[Path] = None
        self._build_ui()
        self._build_menus()
        self._connect_signals()
        self._refresh_statistics()
        self._update_undo_redo()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("rootWidget")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("topBar")
        header.setFixedHeight(68)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(34, 0, 34, 0)
        header_layout.setSpacing(16)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brandTitle")
        brand_sub = QLabel("Write, format and export a real PDF.")
        brand_sub.setObjectName("brandSub")
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setStyleSheet("color: #536174; max-height: 24px;")
        header_layout.addWidget(brand)
        header_layout.addWidget(divider)
        header_layout.addWidget(brand_sub)
        header_layout.addStretch(1)
        offline_label = QLabel("●  Offline · Private")
        offline_label.setStyleSheet("color: #c5d0dc; font-size: 12px;")
        header_layout.addWidget(offline_label)
        root_layout.addWidget(header)

        content = QWidget()
        content.setMaximumWidth(1280)
        body = QVBoxLayout(content)
        body.setContentsMargins(34, 20, 34, 24)
        body.setSpacing(14)

        crumb_row = QHBoxLayout()
        crumb_row.setSpacing(10)
        crumb = QLabel("TOOLS   /   TEXT TO PDF CONVERTER")
        crumb.setObjectName("crumb")
        crumb_row.addWidget(crumb)
        crumb_row.addStretch(1)
        self.open_button = QPushButton("Open .txt")
        self.sample_button = QPushButton("Load sample")
        self.clear_button = QPushButton("Clear editor")
        self.clear_button.setObjectName("dangerButton")
        for button in (self.open_button, self.sample_button, self.clear_button):
            button.setMinimumHeight(34)
        crumb_row.addWidget(self.open_button)
        crumb_row.addWidget(self.sample_button)
        crumb_row.addWidget(self.clear_button)
        body.addLayout(crumb_row)

        self.editor_panel = QFrame()
        self.editor_panel.setObjectName("editorPanel")
        self.editor_panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout = QVBoxLayout(self.editor_panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)

        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        toolbar_layout = QHBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(14, 9, 14, 9)
        toolbar_layout.setSpacing(5)

        self.undo_button = self._tool_button("↶", "Undo")
        self.redo_button = self._tool_button("↷", "Redo")
        toolbar_layout.addWidget(self.undo_button)
        toolbar_layout.addWidget(self.redo_button)
        toolbar_layout.addWidget(self._separator())

        self.font_combo = QComboBox()
        self.font_combo.setMinimumWidth(145)
        self.font_combo.setMaximumWidth(185)
        families = sorted(set(QFontDatabase().families()))
        for family in families:
            self.font_combo.addItem(family)
        preferred = "Arial" if "Arial" in families else ("Helvetica" if "Helvetica" in families else self.font_combo.itemText(0))
        self.font_combo.setCurrentText(preferred)
        self.font_combo.setToolTip("Font family")
        self.size_combo = QComboBox()
        self.size_combo.setEditable(True)
        self.size_combo.setFixedWidth(66)
        self.size_combo.addItems(["8", "9", "10", "11", "12", "14", "16", "18", "20", "22", "24", "28", "32", "36", "48", "72"])
        self.size_combo.setCurrentText("12")
        self.size_combo.setToolTip("Font size")
        self.style_combo = QComboBox()
        self.style_combo.setMinimumWidth(125)
        self.style_combo.addItems(["Normal text", "Title", "Heading 1", "Heading 2", "Heading 3", "Quote"])
        self.style_combo.setToolTip("Paragraph style")
        toolbar_layout.addWidget(self.font_combo)
        toolbar_layout.addWidget(self.size_combo)
        toolbar_layout.addWidget(self.style_combo)
        toolbar_layout.addWidget(self._separator())

        self.bold_button = self._tool_button("B", "Bold (Ctrl+B)", checkable=True)
        self.bold_button.setStyleSheet("font-weight: 800;")
        self.italic_button = self._tool_button("I", "Italic (Ctrl+I)", checkable=True)
        self.italic_button.setStyleSheet("font-style: italic;")
        self.underline_button = self._tool_button("U", "Underline (Ctrl+U)", checkable=True)
        self.underline_button.setStyleSheet("text-decoration: underline;")
        self.strike_button = self._tool_button("S̶", "Strikethrough", checkable=True)
        self.foreground_button = self._tool_button("A", "Text color")
        self.foreground_button.setStyleSheet("font-weight: 700; border-bottom: 3px solid #dc5b79;")
        self.highlight_button = self._tool_button("▰", "Text highlight")
        self.highlight_button.setStyleSheet("color: #b58a17; font-weight: 700;")
        for button in (self.bold_button, self.italic_button, self.underline_button, self.strike_button,
                       self.foreground_button, self.highlight_button):
            toolbar_layout.addWidget(button)
        toolbar_layout.addWidget(self._separator())

        self.bullet_button = self._tool_button("• List", "Bulleted list")
        self.number_button = self._tool_button("1. List", "Numbered list")
        toolbar_layout.addWidget(self.bullet_button)
        toolbar_layout.addWidget(self.number_button)
        toolbar_layout.addWidget(self._separator())

        self.align_left_button = self._tool_button("≡", "Align left", checkable=True)
        self.align_center_button = self._tool_button("☰", "Align center", checkable=True)
        self.align_right_button = self._tool_button("≡", "Align right", checkable=True)
        self.align_justify_button = self._tool_button("▤", "Justify", checkable=True)
        self.align_left_button.setChecked(True)
        for button in (self.align_left_button, self.align_center_button, self.align_right_button, self.align_justify_button):
            toolbar_layout.addWidget(button)
        toolbar_layout.addWidget(self._separator())
        self.link_button = self._tool_button("↗", "Insert or edit link")
        self.clear_format_button = self._tool_button("Tx", "Clear formatting")
        toolbar_layout.addWidget(self.link_button)
        toolbar_layout.addWidget(self.clear_format_button)
        toolbar_layout.addStretch(1)
        panel_layout.addWidget(toolbar)

        self.editor = DropTextEdit()
        self.editor.setObjectName("editor")
        self.editor.setPlaceholderText(
            "Start writing, paste your text or drop a .txt file here. Select any text to change its font, size, color or highlight, then export a PDF.\n\nLoad sample to see an example."
        )
        self.editor.setAcceptRichText(True)
        default_font = QFont(preferred, 12)
        self.editor.setFont(default_font)
        self.editor.document().setDefaultFont(default_font)
        self.editor.setTabChangesFocus(False)
        panel_layout.addWidget(self.editor, 1)

        status = QFrame()
        status.setObjectName("statusBar")
        status_layout = QHBoxLayout(status)
        status_layout.setContentsMargins(14, 9, 14, 9)
        self.stats_label = QLabel("0 words · 0 characters · 1 page (A4)")
        self.stats_label.setObjectName("statText")
        self.cursor_label = QLabel("Ready")
        self.cursor_label.setObjectName("muted")
        status_layout.addWidget(self.stats_label)
        status_layout.addStretch(1)
        status_layout.addWidget(self.cursor_label)
        panel_layout.addWidget(status)
        body.addWidget(self.editor_panel, 1)

        settings_panel = QFrame()
        settings_panel.setObjectName("settingsPanel")
        settings_layout = QVBoxLayout(settings_panel)
        settings_layout.setContentsMargins(18, 14, 18, 14)
        settings_layout.setSpacing(10)
        settings_title = QLabel("PDF PAGE SETUP")
        settings_title.setObjectName("sectionTitle")
        settings_layout.addWidget(settings_title)

        options = QHBoxLayout()
        options.setSpacing(12)
        self.paper_combo = QComboBox()
        self.paper_combo.addItems(list(PAGE_SIZES.keys()))
        self.paper_combo.setCurrentText("A4")
        self.orientation_combo = QComboBox()
        self.orientation_combo.addItem("Portrait", "portrait")
        self.orientation_combo.addItem("Landscape", "landscape")
        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(0, 60)
        self.margin_spin.setValue(20)
        self.margin_spin.setSuffix(" mm")
        self.line_spacing_combo = QComboBox()
        self.line_spacing_combo.addItems(["1.0", "1.15", "1.5", "2.0"])
        self.line_spacing_combo.setCurrentText("1.15")
        self.filename_edit = QLineEdit("document")
        self.filename_edit.setPlaceholderText("PDF file name")
        self.filename_edit.setMinimumWidth(150)
        self.page_numbers_check = QCheckBox("Page numbers")
        self.page_numbers_check.setChecked(False)

        options.addWidget(self._field("Page size", self.paper_combo))
        options.addWidget(self._field("Orientation", self.orientation_combo))
        options.addWidget(self._field("Margin", self.margin_spin))
        options.addWidget(self._field("Line spacing", self.line_spacing_combo))
        options.addWidget(self._field("File name", self.filename_edit), 1)
        options.addWidget(self.page_numbers_check, 0, Qt.AlignmentFlag.AlignVCenter)
        settings_layout.addLayout(options)
        body.addWidget(settings_panel)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        note = QLabel("Your documents stay on this device. No text is uploaded.")
        note.setObjectName("privacyNote")
        bottom.addWidget(note)
        bottom.addStretch(1)
        self.export_button = QPushButton("Export PDF  →")
        self.export_button.setObjectName("primaryButton")
        self.export_button.setMinimumWidth(170)
        self.export_button.setMinimumHeight(42)
        bottom.addWidget(self.export_button)
        body.addLayout(bottom)

        root_layout.addWidget(content, 1, Qt.AlignmentFlag.AlignHCenter)
        self.setCentralWidget(root)
        self.setStyleSheet(APP_STYLE)

        # Slightly smaller controls make the toolbar fit on common laptop screens.
        self.font_combo.setMinimumHeight(34)
        self.size_combo.setMinimumHeight(34)
        self.style_combo.setMinimumHeight(34)

    def _field(self, label: str, widget: QWidget) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        title = QLabel(label)
        title.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(widget)
        return wrapper

    def _tool_button(self, text: str, tooltip: str, checkable: bool = False) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        button.setToolTip(tooltip)
        button.setCheckable(checkable)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _separator(self) -> QFrame:
        separator = QFrame()
        separator.setObjectName("separator")
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setFixedHeight(26)
        return separator

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        open_action = QAction("Open TXT…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_txt)
        export_action = QAction("Export PDF…", self)
        export_action.setShortcut(QKeySequence("Ctrl+Shift+E"))
        export_action.triggered.connect(self.export_pdf)
        sample_action = QAction("Load sample", self)
        sample_action.triggered.connect(self.load_sample)
        clear_action = QAction("Clear editor", self)
        clear_action.triggered.connect(self.clear_editor)
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        for action in (open_action, export_action, sample_action, clear_action):
            file_menu.addAction(action)
        file_menu.addSeparator()
        file_menu.addAction(exit_action)

        edit_menu = self.menuBar().addMenu("Edit")
        for label, shortcut, slot in (
            ("Undo", QKeySequence.StandardKey.Undo, self.editor.undo),
            ("Redo", QKeySequence.StandardKey.Redo, self.editor.redo),
            ("Select all", QKeySequence.StandardKey.SelectAll, self.editor.selectAll),
        ):
            action = QAction(label, self)
            action.setShortcut(shortcut)
            action.triggered.connect(slot)
            edit_menu.addAction(action)

        help_menu = self.menuBar().addMenu("Help")
        about_action = QAction("About Text to PDF", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    # ------------------------------------------------------------- signals
    def _connect_signals(self) -> None:
        self.open_button.clicked.connect(self.open_txt)
        self.sample_button.clicked.connect(self.load_sample)
        self.clear_button.clicked.connect(self.clear_editor)
        self.export_button.clicked.connect(self.export_pdf)
        self.undo_button.clicked.connect(self.editor.undo)
        self.redo_button.clicked.connect(self.editor.redo)

        self.bold_button.clicked.connect(lambda checked: self._toggle_char_format("bold", checked))
        self.italic_button.clicked.connect(lambda checked: self._toggle_char_format("italic", checked))
        self.underline_button.clicked.connect(lambda checked: self._toggle_char_format("underline", checked))
        self.strike_button.clicked.connect(lambda checked: self._toggle_char_format("strike", checked))
        self.foreground_button.clicked.connect(self.choose_text_color)
        self.highlight_button.clicked.connect(self.choose_highlight_color)
        self.bullet_button.clicked.connect(lambda: self._insert_list(QTextListFormat.Style.ListDisc))
        self.number_button.clicked.connect(lambda: self._insert_list(QTextListFormat.Style.ListDecimal))
        self.align_left_button.clicked.connect(lambda: self._align(Qt.AlignmentFlag.AlignLeft))
        self.align_center_button.clicked.connect(lambda: self._align(Qt.AlignmentFlag.AlignHCenter))
        self.align_right_button.clicked.connect(lambda: self._align(Qt.AlignmentFlag.AlignRight))
        self.align_justify_button.clicked.connect(lambda: self._align(Qt.AlignmentFlag.AlignJustify))
        self.link_button.clicked.connect(self.insert_link)
        self.clear_format_button.clicked.connect(self.clear_formatting)

        self.font_combo.activated.connect(lambda _index: self.apply_font_family())
        self.size_combo.activated.connect(lambda _index: self.apply_font_size())
        self.size_combo.lineEdit().returnPressed.connect(self.apply_font_size)
        self.style_combo.activated.connect(lambda _index: self.apply_paragraph_style())
        self.editor.textChanged.connect(self._schedule_statistics)
        self.editor.cursorPositionChanged.connect(self._update_toolbar_state)
        self.editor.document().undoAvailable.connect(self._update_undo_redo)
        self.editor.document().redoAvailable.connect(self._update_undo_redo)
        self.editor.fileDropped.connect(self._load_txt_path)
        for widget in (self.paper_combo, self.orientation_combo, self.margin_spin, self.line_spacing_combo):
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self._schedule_statistics)
            else:
                widget.valueChanged.connect(self._schedule_statistics)

        self._stats_timer = QTimer(self)
        self._stats_timer.setSingleShot(True)
        self._stats_timer.setInterval(300)
        self._stats_timer.timeout.connect(self._refresh_statistics)

    # -------------------------------------------------------- editing tools
    def _toggle_char_format(self, kind: str, enabled: bool) -> None:
        fmt = QTextCharFormat()
        if kind == "bold":
            fmt.setFontWeight(QFont.Weight.Bold if enabled else QFont.Weight.Normal)
        elif kind == "italic":
            fmt.setFontItalic(enabled)
        elif kind == "underline":
            fmt.setFontUnderline(enabled)
        elif kind == "strike":
            fmt.setFontStrikeOut(enabled)
        self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def apply_font_family(self) -> None:
        family = self.font_combo.currentText().strip()
        if family:
            fmt = QTextCharFormat()
            fmt.setFontFamily(family)
            self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def apply_font_size(self) -> None:
        try:
            size = float(self.size_combo.currentText())
            if not 1 <= size <= 200:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Invalid font size", "Enter a font size between 1 and 200 pt.")
            self.size_combo.setCurrentText("12")
            return
        fmt = QTextCharFormat()
        fmt.setFontPointSize(size)
        self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def apply_paragraph_style(self) -> None:
        style = self.style_combo.currentText()
        fmt = QTextCharFormat()
        block = QTextBlockFormat()
        if style == "Title":
            fmt.setFontPointSize(25)
            fmt.setFontWeight(QFont.Weight.Bold)
            block.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            block.setTopMargin(8)
            block.setBottomMargin(14)
        elif style == "Heading 1":
            fmt.setFontPointSize(21)
            fmt.setFontWeight(QFont.Weight.Bold)
            block.setTopMargin(14)
            block.setBottomMargin(8)
        elif style == "Heading 2":
            fmt.setFontPointSize(17)
            fmt.setFontWeight(QFont.Weight.Bold)
            block.setTopMargin(11)
            block.setBottomMargin(6)
        elif style == "Heading 3":
            fmt.setFontPointSize(14)
            fmt.setFontWeight(QFont.Weight.Bold)
            block.setTopMargin(9)
            block.setBottomMargin(5)
        elif style == "Quote":
            fmt.setFontItalic(True)
            fmt.setForeground(QBrush(QColor("#64748b")))
            block.setLeftMargin(22)
            block.setTopMargin(6)
            block.setBottomMargin(6)
        else:
            fmt.setFontPointSize(12)
            fmt.setFontWeight(QFont.Weight.Normal)
            fmt.setFontItalic(False)
            block.setLeftMargin(0)
            block.setTopMargin(0)
            block.setBottomMargin(6)
            block.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.editor.mergeCurrentCharFormat(fmt)
        cursor = self.editor.textCursor()
        cursor.mergeBlockFormat(block)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def _insert_list(self, style: QTextListFormat.Style) -> None:
        cursor = self.editor.textCursor()
        cursor.beginEditBlock()
        list_format = QTextListFormat()
        list_format.setStyle(style)
        list_format.setIndent(1)
        cursor.createList(list_format)
        cursor.endEditBlock()
        self.editor.setFocus()

    def _align(self, alignment: Qt.AlignmentFlag) -> None:
        self.editor.setAlignment(alignment)
        self.editor.setFocus()

    def choose_text_color(self) -> None:
        color = QColorDialog.getColor(QColor("#334155"), self, "Choose text color")
        if color.isValid():
            fmt = QTextCharFormat()
            fmt.setForeground(QBrush(color))
            self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def choose_highlight_color(self) -> None:
        color = QColorDialog.getColor(QColor("#fff2a8"), self, "Choose highlight color")
        if color.isValid():
            fmt = QTextCharFormat()
            fmt.setBackground(QBrush(color))
            self.editor.mergeCurrentCharFormat(fmt)
        self.editor.setFocus()

    def insert_link(self) -> None:
        cursor = self.editor.textCursor()
        existing = cursor.charFormat().anchorHref()
        from PyQt6.QtWidgets import QInputDialog
        url, accepted = QInputDialog.getText(self, "Insert link", "URL:", text=existing or "https://")
        if not accepted or not url.strip():
            return
        url = url.strip()
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url
        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(url)
        fmt.setForeground(QBrush(QColor("#2563eb")))
        fmt.setFontUnderline(True)
        if not cursor.hasSelection():
            cursor.insertText(url, fmt)
            self.editor.setTextCursor(cursor)
        else:
            cursor.mergeCharFormat(fmt)
        self.editor.setFocus()

    def clear_formatting(self) -> None:
        cursor = self.editor.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        fmt = QTextCharFormat()
        fmt.setFontFamily(self.editor.font().family())
        fmt.setFontPointSize(12)
        fmt.setFontWeight(QFont.Weight.Normal)
        fmt.setFontItalic(False)
        fmt.setFontUnderline(False)
        fmt.setFontStrikeOut(False)
        fmt.setForeground(QBrush(QColor("#334155")))
        fmt.setBackground(QBrush())
        fmt.setAnchor(False)
        cursor.mergeCharFormat(fmt)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def _update_toolbar_state(self) -> None:
        fmt = self.editor.currentCharFormat()
        blockers = [QSignalBlocker(widget) for widget in (
            self.bold_button, self.italic_button, self.underline_button, self.strike_button,
            self.align_left_button, self.align_center_button, self.align_right_button, self.align_justify_button,
            self.font_combo, self.size_combo
        )]
        self.bold_button.setChecked(fmt.fontWeight() >= QFont.Weight.Bold)
        self.italic_button.setChecked(fmt.fontItalic())
        self.underline_button.setChecked(fmt.fontUnderline())
        self.strike_button.setChecked(fmt.fontStrikeOut())
        alignment = self.editor.alignment()
        self.align_left_button.setChecked(bool(alignment & Qt.AlignmentFlag.AlignLeft))
        self.align_center_button.setChecked(bool(alignment & Qt.AlignmentFlag.AlignHCenter))
        self.align_right_button.setChecked(bool(alignment & Qt.AlignmentFlag.AlignRight))
        self.align_justify_button.setChecked(bool(alignment & Qt.AlignmentFlag.AlignJustify))
        family = fmt.fontFamily() or self.editor.currentFont().family()
        if family and self.font_combo.findText(family) >= 0:
            self.font_combo.setCurrentText(family)
        point_size = fmt.fontPointSize() or self.editor.currentFont().pointSizeF()
        if point_size > 0:
            self.size_combo.setCurrentText(str(int(round(point_size))))
        del blockers
        self.cursor_label.setText(f"Line {self.editor.textCursor().blockNumber() + 1}")

    def _update_undo_redo(self, *_args) -> None:
        self.undo_button.setEnabled(self.editor.document().isUndoAvailable())
        self.redo_button.setEnabled(self.editor.document().isRedoAvailable())

    # ------------------------------------------------------------- file ops
    def open_txt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open text file", "", "Text files (*.txt);;All files (*.*)")
        if path:
            self._load_txt_path(path)

    def _load_txt_path(self, path: str) -> None:
        file_path = Path(path)
        try:
            data = file_path.read_bytes()
            text = None
            for encoding in ("utf-8-sig", "utf-16", "gb18030", "cp1252"):
                try:
                    text = data.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            if text is None:
                raise UnicodeDecodeError("unknown", data, 0, min(1, len(data)), "Unable to decode file")
            self.editor.setPlainText(text)
            self.filename_edit.setText(file_path.stem)
            self.cursor_label.setText(f"Opened {file_path.name}")
        except Exception as exc:
            QMessageBox.critical(self, "Could not open file", f"The text file could not be opened.\n\n{exc}")

    def load_sample(self) -> None:
        sample = (
            "A Simple Guide to Better Notes\n"
            "Turn everyday writing into a clean, shareable PDF.\n\n"
            "Why use a PDF?\n"
            "PDF files preserve layout and typography across different devices. They are useful for reports, study notes, meeting summaries and project documentation.\n\n"
            "A few practical tips\n"
            "Keep headings short and descriptive.\n"
            "Use lists to make steps easier to scan.\n"
            "Leave enough page margin for comfortable reading and printing.\n\n"
            "Example checklist\n"
            "Draft your content\n"
            "Review spelling and formatting\n"
            "Choose a page size and margin\n"
            "Export and share the PDF\n\n"
            "Made with Text to PDF Converter.\n"
            "Your content stays on your own device."
        )
        self.editor.setPlainText(sample)
        self.filename_edit.setText("sample-document")
        self.editor.moveCursor(QTextCursor.MoveOperation.Start)
        self.cursor_label.setText("Sample loaded")

    def clear_editor(self) -> None:
        if not self.editor.toPlainText().strip():
            return
        answer = QMessageBox.question(
            self,
            "Clear editor?",
            "This will remove all text and formatting from the editor.",
            QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Yes,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.editor.clear()
            self.filename_edit.setText("document")
            self.cursor_label.setText("Editor cleared")

    # ------------------------------------------------------------ PDF output
    def _make_export_document(self, page_width_px: float, page_height_px: float) -> QTextDocument:
        doc = QTextDocument()
        source = self.editor.document()
        doc.setDefaultFont(source.defaultFont())
        doc.setDefaultStyleSheet(source.defaultStyleSheet())
        doc.setHtml(source.toHtml())
        # Convert the selected margin in millimetres to logical pixels at 96 DPI.
        margin_px = self.margin_spin.value() * 96.0 / 25.4
        doc.setDocumentMargin(margin_px)
        doc.setPageSize(QSizeF(page_width_px, page_height_px))
        self._apply_line_spacing(doc, float(self.line_spacing_combo.currentText()))
        return doc

    @staticmethod
    def _apply_line_spacing(doc: QTextDocument, multiplier: float) -> None:
        block = doc.begin()
        while block.isValid():
            cursor = QTextCursor(block)
            fmt = block.blockFormat()
            fmt.setLineHeight(multiplier * 100.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight)
            cursor.setBlockFormat(fmt)
            block = block.next()

    def _page_dimensions_px(self) -> tuple[float, float]:
        paper = self.paper_combo.currentText()
        width_mm, height_mm = PAGE_MM[paper]
        if self.orientation_combo.currentData() == "landscape":
            width_mm, height_mm = height_mm, width_mm
        return width_mm * 96.0 / 25.4, height_mm * 96.0 / 25.4

    def export_pdf(self) -> None:
        name = self.filename_edit.text().strip() or "document"
        name = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .") or "document"
        default_path = str(Path.home() / "Desktop" / f"{name}.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Export PDF", default_path, "PDF files (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"

        try:
            page_w, page_h = self._page_dimensions_px()
            doc = self._make_export_document(page_w, page_h)

            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(path)
            printer.setResolution(96)
            printer.setFullPage(True)
            printer.setPageSize(QPageSize(PAGE_SIZES[self.paper_combo.currentText()]))
            orientation = (
                QPageLayout.Orientation.Landscape
                if self.orientation_combo.currentData() == "landscape"
                else QPageLayout.Orientation.Portrait
            )
            printer.setPageOrientation(orientation)
            # QTextDocument handles the margins, allowing exact 0-60 mm settings.
            printer.setPageMargins(0, 0, 0, 0, QPageLayout.Unit.Millimeter)

            page_count = max(1, doc.pageCount())
            painter = QPainter()
            if not painter.begin(printer):
                raise RuntimeError("Could not start the PDF painter.")
            try:
                for page in range(page_count):
                    if page > 0 and not printer.newPage():
                        raise RuntimeError(f"Could not create PDF page {page + 1}.")
                    painter.save()
                    # Paint this document page into the current PDF page.
                    page_clip = QRectF(0, page * page_h, page_w, page_h)
                    painter.translate(0, -page * page_h)
                    painter.setClipRect(page_clip)
                    context = QAbstractTextDocumentLayout.PaintContext()
                    context.clip = page_clip
                    doc.documentLayout().draw(painter, context)
                    painter.restore()

                    if self.page_numbers_check.isChecked():
                        painter.save()
                        painter.setPen(QColor("#7b8794"))
                        painter.setFont(QFont("Arial", 8))
                        footer_y = page_h - max(12.0, self.margin_spin.value() * 96.0 / 25.4 * 0.42)
                        painter.drawText(
                            0,
                            int(footer_y),
                            int(page_w - 18),
                            16,
                            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                            f"{page + 1} / {page_count}",
                        )
                        painter.restore()
            finally:
                painter.end()

            self._last_export_path = Path(path)
            self.cursor_label.setText(f"Exported {Path(path).name}")
            box = QMessageBox(self)
            box.setWindowTitle("PDF exported")
            box.setText(f"Your PDF has been created successfully.\n\n{path}")
            open_button = box.addButton("Open PDF", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Done", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() == open_button:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        except Exception as exc:
            QMessageBox.critical(self, "PDF export failed", f"The PDF could not be created.\n\n{exc}")

    # --------------------------------------------------------- page statistics
    def _schedule_statistics(self, *_args) -> None:
        self._stats_timer.start()

    def _refresh_statistics(self) -> None:
        text = self.editor.toPlainText()
        words = re.findall(r"[\u3400-\u9fff]+|[A-Za-z0-9_]+(?:['’\-][A-Za-z0-9_]+)*", text)
        chars = len(text)
        width_px, height_px = self._page_dimensions_px()
        doc = QTextDocument()
        doc.setDefaultFont(self.editor.document().defaultFont())
        doc.setHtml(self.editor.document().toHtml())
        margin_px = self.margin_spin.value() * 96.0 / 25.4
        doc.setDocumentMargin(margin_px)
        doc.setPageSize(QSizeF(width_px, height_px))
        self._apply_line_spacing(doc, float(self.line_spacing_combo.currentText()))
        pages = max(1, doc.pageCount())
        page_label = self.paper_combo.currentText()
        self.stats_label.setText(f"{len(words):,} words  ·  {chars:,} characters  ·  {pages} page{'s' if pages != 1 else ''} ({page_label})")

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            "About Text to PDF",
            "Text to PDF Converter\n\n"
            "A local desktop writing tool built with Python and PyQt6.\n"
            "Formatting and PDF export are performed on your computer; no content is uploaded.",
        )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("LocalTools")
    app.setStyle("Fusion")
    window = TextToPDFWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
