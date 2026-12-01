#!/usr/bin/env python3
"""Text to PDF Converter（桌面版 / PySide6）
运行:  pip install PySide6
       python text_to_pdf_desktop.py
"""
import os
import re
import sys

from PySide6.QtCore import QMarginsF, QSizeF, Qt, QTimer, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QPageLayout,
                           QPageSize, QPdfWriter, QTextCharFormat, QTextCursor, QTextListFormat)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QColorDialog, QComboBox, QFileDialog,
                               QFontComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel,
                               QMessageBox, QPushButton, QTextEdit, QToolBar, QToolButton,
                               QVBoxLayout, QWidget)

BASE_SIZE = 12
HEADINGS = [(BASE_SIZE, False), (24, True), (18, True), (14, True)]
PAGES = {"A4": (QPageSize.PageSizeId.A4, 210, 297), "Letter": (QPageSize.PageSizeId.Letter, 215.9, 279.4)}
MARGIN_MM = 20
PLACEHOLDER = ("Start writing, paste your text or drop a .txt file here. Select any text to change "
               "its font, size, color or highlight, then download a PDF. New here? Press Sample below "
               "for an example.")
SAMPLE = """<h1>Text to PDF 示例</h1>
<p>Select any text to change its <b>font</b>, <span style="color:#dc2626">color</span> or
<span style="background-color:#facc15">highlight</span>. 中文也可以正常导出：你好，世界！</p>
<h2>Features</h2>
<ul><li>Bold, <i>italic</i>, <u>underline</u> and <s>strikethrough</s></li>
<li>Bullet &amp; numbered lists</li>
<li>Links: <a href="https://example.com">example.com</a></li></ul>
<ol><li>First step</li><li>Second step</li></ol>
<p align="center">Centered text</p>
<p align="right"><span style="font-family:'Times New Roman';font-size:16pt">Right aligned serif, 16pt</span></p>
<p><span style="font-family:'Courier New'">Monospace: print("hello")</span></p>"""

STYLE = """
QWidget{font-size:14px;color:#1f2937}
#head{background:#2b3a4f}
QToolBar{background:#f8fafc;border:0;border-bottom:1px solid #e2e8f0;padding:6px;spacing:4px}
QToolButton{border:1px solid transparent;border-radius:8px;min-width:30px;min-height:30px;background:transparent}
QToolButton:hover{background:#eef2f7}QToolButton:checked{background:#dbeafe;color:#1d4ed8}
QComboBox{border:1px solid #e2e8f0;border-radius:8px;min-height:30px;padding:0 6px;background:#fff}
QTextEdit{border:0;padding:24px;background:#fff}
#stat{background:#f8fafc;border-top:1px solid #e2e8f0;padding:10px 16px;color:#475569}
QPushButton{border:1px solid #d1d5db;border-radius:8px;min-height:36px;padding:0 18px;background:#fff}
QPushButton:hover{background:#f3f4f6}
#pri{background:#dc2626;color:#fff;border-color:#dc2626;font-weight:600}#pri:hover{background:#b91c1c}
#dng{color:#dc2626;border-color:#fecaca}
"""


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "gb18030", "big5", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass


class Editor(QTextEdit):
    """粘贴一律转纯文本；支持拖入 .txt 文件。"""

    def canInsertFromMimeData(self, src):
        return src.hasText() or src.hasUrls()

    def insertFromMimeData(self, src):
        for u in src.urls():
            if u.toLocalFile().lower().endswith(".txt"):
                self.insertPlainText(read_text(u.toLocalFile()))
                return
        if src.hasText():
            self.insertPlainText(src.text())


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Text to PDF Converter")
        self.resize(1100, 780)
        fams = QFontDatabase.families()
        self.base_family = next((f for f in ("Helvetica", "Arial") if f in fams), QApplication.font().family())
        self.colors = {"fg": QColor("#dc2626"), "bg": QColor("#facc15")}

        head = QLabel("<span style='color:#fff;font-size:22px;font-weight:700'>Text to PDF Converter</span>"
                      "&nbsp;&nbsp;<span style='color:#9aa7b8'>Write, format and export a real PDF.</span>")
        head.setObjectName("head")
        head.setContentsMargins(20, 12, 20, 12)

        self.ed = Editor()
        self.ed.setPlaceholderText(PLACEHOLDER)
        self.ed.setAcceptRichText(False)
        self.ed.document().setDefaultFont(QFont(self.base_family, BASE_SIZE))
        self.ed.setFont(QFont(self.base_family, BASE_SIZE))

        self.stat = QLabel()
        self.stat.setObjectName("stat")
        self.build_toolbar()

        card = QFrame()
        card.setStyleSheet("QFrame#card{border:1px solid #e2e8f0;border-radius:14px}")
        card.setObjectName("card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        for w in (self.tb, self.ed, self.stat):
            cl.addWidget(w)

        sample, clear = QPushButton("Sample"), QPushButton("Clear")
        clear.setObjectName("dng")
        self.psize = QComboBox()
        self.psize.addItems(list(PAGES))
        dl = QPushButton("Download PDF")
        dl.setObjectName("pri")
        sample.clicked.connect(lambda: (self.ed.setHtml(SAMPLE), self.ed.setFocus()))
        clear.clicked.connect(self.clear)
        dl.clicked.connect(self.export)
        self.psize.currentIndexChanged.connect(self.update_stats)
        row = QHBoxLayout()
        for w in (sample, clear):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(QLabel("Page:"))
        row.addWidget(self.psize)
        row.addWidget(dl)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(head)
        body = QVBoxLayout()
        body.setContentsMargins(24, 20, 24, 20)
        body.addWidget(card, 1)
        body.addLayout(row)
        lay.addLayout(body, 1)
        self.setStyleSheet(STYLE)

        self.timer = QTimer(self, singleShot=True, interval=400)
        self.timer.timeout.connect(self.update_pages)
        self.pages = 1
        self.ed.textChanged.connect(self.update_stats)
        self.ed.currentCharFormatChanged.connect(self.sync)
        self.ed.cursorPositionChanged.connect(self.sync)
        self.update_stats()

    # ------------------------------------------------------------ 工具栏
    def btn(self, text, tip, slot, checkable=False, style=""):
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.NoFocus)
        if style:
            b.setStyleSheet(style)
        (b.clicked.connect(slot) if not checkable else b.toggled.connect(slot))
        self.tb.addWidget(b)
        return b

    def build_toolbar(self):
        self.tb = QToolBar()
        self.undo = self.btn("↶", "Undo", lambda: self.ed.undo())
        self.redo = self.btn("↷", "Redo", lambda: self.ed.redo())
        self.undo.setEnabled(False)
        self.redo.setEnabled(False)
        self.ed.undoAvailable.connect(self.undo.setEnabled)
        self.ed.redoAvailable.connect(self.redo.setEnabled)
        self.tb.addSeparator()

        self.font_box = QFontComboBox()
        self.font_box.setCurrentFont(QFont(self.base_family))
        self.font_box.setMaximumWidth(170)
        self.font_box.textActivated.connect(lambda f: self.merge(font_families=[f]))
        self.size_box = QComboBox()
        self.size_box.setEditable(True)
        self.size_box.addItems([str(n) for n in (8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48)])
        self.size_box.setCurrentText(str(BASE_SIZE))
        self.size_box.setMinimumWidth(70)
        self.size_box.textActivated.connect(self.set_size)
        self.size_box.lineEdit().returnPressed.connect(lambda: self.set_size(self.size_box.currentText()))
        self.blk_box = QComboBox()
        self.blk_box.addItems(["Normal text", "Heading 1", "Heading 2", "Heading 3"])
        self.blk_box.activated.connect(self.set_block)
        for w in (self.font_box, self.size_box, self.blk_box):
            self.tb.addWidget(w)
        self.tb.addSeparator()

        self.b_bold = self.btn("B", "Bold (Ctrl+B)", lambda c: self.merge(bold=c), True, "font-weight:bold")
        self.b_ital = self.btn("I", "Italic (Ctrl+I)", lambda c: self.merge(italic=c), True, "font-style:italic")
        self.b_under = self.btn("U", "Underline (Ctrl+U)", lambda c: self.merge(under=c), True, "text-decoration:underline")
        self.b_strike = self.btn("S", "Strikethrough", lambda c: self.merge(strike=c), True, "text-decoration:line-through")
        self.tb.addSeparator()
        self.b_fg = self.btn("A", "Text color", lambda: self.pick("fg"))
        self.b_bg = self.btn("✎", "Highlight", lambda: self.pick("bg"))
        for k in self.colors:
            self.paint_btn(k)
        self.tb.addSeparator()
        self.btn("• ≡", "Bullet list", lambda: self.toggle_list(QTextListFormat.Style.ListDisc))
        self.btn("1.≡", "Numbered list", lambda: self.toggle_list(QTextListFormat.Style.ListDecimal))
        self.tb.addSeparator()
        self.aligns = QButtonGroup(self)
        self.align_btns = []
        for txt, tip, a in (("⇤", "Align left", Qt.AlignLeft), ("↔", "Center", Qt.AlignHCenter),
                            ("⇥", "Align right", Qt.AlignRight)):
            b = self.btn(txt, tip, lambda c, a=a: c and self.ed.setAlignment(a), True)
            self.aligns.addButton(b)
            self.align_btns.append((b, a))
        self.tb.addSeparator()
        self.btn("🔗", "Insert link", self.add_link)
        self.btn("⌫", "Clear formatting", self.clear_format)

    def paint_btn(self, k):
        b = self.b_fg if k == "fg" else self.b_bg
        b.setStyleSheet(f"border-bottom:3px solid {self.colors[k].name()};border-radius:0")

    # ------------------------------------------------------------ 格式操作
    def merge(self, bold=None, italic=None, under=None, strike=None, font_families=None, size=None):
        f = QTextCharFormat()
        if bold is not None:
            f.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        if italic is not None:
            f.setFontItalic(italic)
        if under is not None:
            f.setFontUnderline(under)
        if strike is not None:
            f.setFontStrikeOut(strike)
        if font_families:
            f.setFontFamilies(font_families)
        if size:
            f.setFontPointSize(size)
        self.ed.mergeCurrentCharFormat(f)
        self.ed.setFocus()

    def set_size(self, text):
        try:
            n = float(text)
        except ValueError:
            return
        if 4 <= n <= 200:
            self.merge(size=n)

    def pick(self, k):
        c = QColorDialog.getColor(self.colors[k], self, "Choose color")
        if not c.isValid():
            return
        self.colors[k] = c
        self.paint_btn(k)
        f = QTextCharFormat()
        (f.setForeground if k == "fg" else f.setBackground)(c)
        self.ed.mergeCurrentCharFormat(f)
        self.ed.setFocus()

    def block_range(self):
        c = self.ed.textCursor()
        s, e = sorted((c.selectionStart(), c.selectionEnd()))
        r = QTextCursor(self.ed.document())
        r.setPosition(s)
        r.movePosition(QTextCursor.StartOfBlock)
        r.setPosition(e, QTextCursor.KeepAnchor)
        r.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        return r

    def set_block(self, i):
        size, bold = HEADINGS[i]
        f = QTextCharFormat()
        f.setFontPointSize(size)
        f.setFontWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
        self.block_range().mergeCharFormat(f)
        self.ed.mergeCurrentCharFormat(f)
        self.ed.setFocus()

    def toggle_list(self, style):
        c = self.ed.textCursor()
        cur = c.currentList()
        if cur and cur.format().style() == style:
            c.beginEditBlock()
            r = self.block_range()
            blk, end = self.ed.document().findBlock(r.selectionStart()), r.selectionEnd()
            while blk.isValid() and blk.position() <= end:
                if blk.textList():
                    blk.textList().remove(blk)
                    bc = QTextCursor(blk)
                    bf = bc.blockFormat()
                    bf.setIndent(0)
                    bc.setBlockFormat(bf)
                blk = blk.next()
            c.endEditBlock()
        else:
            c.createList(style)
        self.ed.setFocus()

    def add_link(self):
        url, ok = QInputDialog.getText(self, "Insert link", "URL:", text="https://")
        if not ok or not url.strip():
            return
        c = self.ed.textCursor()
        f = QTextCharFormat()
        f.setAnchor(True)
        f.setAnchorHref(url.strip())
        f.setForeground(QColor("#1155cc"))
        f.setFontUnderline(True)
        if c.hasSelection():
            c.mergeCharFormat(f)
        else:
            c.insertText(url.strip(), f)
        self.ed.setFocus()

    def clear_format(self):
        c = self.ed.textCursor()
        if c.hasSelection():
            c.setCharFormat(QTextCharFormat())
        self.ed.setCurrentCharFormat(QTextCharFormat())
        self.ed.setFocus()

    def clear(self):
        if not self.ed.toPlainText().strip() or QMessageBox.question(self, "Clear", "Clear all text?") == QMessageBox.Yes:
            self.ed.clear()

    # ------------------------------------------------------------ 状态同步
    def sync(self, *_):
        f = self.ed.currentCharFormat()
        size = f.fontPointSize() or BASE_SIZE
        bold = f.fontWeight() >= 600
        fam = (f.fontFamilies() or [self.base_family])[0]
        for b, v in ((self.b_bold, bold), (self.b_ital, f.fontItalic()),
                     (self.b_under, f.fontUnderline()), (self.b_strike, f.fontStrikeOut())):
            b.blockSignals(True)
            b.setChecked(bool(v))
            b.blockSignals(False)
        for w, fn in ((self.font_box, lambda: self.font_box.setCurrentFont(QFont(fam))),
                      (self.size_box, lambda: self.size_box.setCurrentText(f"{size:g}"))):
            w.blockSignals(True)
            fn()
            w.blockSignals(False)
        idx = next((i for i, (s, bd) in enumerate(HEADINGS) if i and bd == bold and s == size), 0)
        self.blk_box.setCurrentIndex(idx)
        al = self.ed.alignment()
        for b, a in self.align_btns:
            b.blockSignals(True)
            b.setChecked(bool(al & a) if a != Qt.AlignLeft else not (al & (Qt.AlignHCenter | Qt.AlignRight)))
            b.blockSignals(False)

    def page_info(self):
        pid, w, h = PAGES[self.psize.currentText()]
        return pid, w, h

    def update_pages(self):
        _, w, h = self.page_info()
        d = self.ed.document().clone()
        d.setPageSize(QSizeF((w - 2 * MARGIN_MM) / 25.4 * 96, (h - 2 * MARGIN_MM) / 25.4 * 96))
        self.pages = max(1, d.pageCount())
        self.update_stats(recount=False)

    def update_stats(self, *_, recount=True):
        t = self.ed.toPlainText()
        words = len(re.findall(r"[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+", t))
        n = self.pages
        self.stat.setText(f"{words} words · {len(t.replace(chr(10), ''))} characters · "
                          f"{n} page{'s' if n > 1 else ''} ({self.psize.currentText()})")
        if recount:
            self.timer.start()

    # ------------------------------------------------------------ 导出
    def export_pdf(self, path):
        pid, _, _ = self.page_info()
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(pid))
        w.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
        w.setResolution(96)  # 与屏幕排版一致，避免文字缩放错误
        w.setTitle(os.path.splitext(os.path.basename(path))[0])
        doc = self.ed.document().clone()
        doc.setDocumentMargin(MARGIN_MM / 25.4 * 96)  # 页边距由文档自身提供
        doc.print_(w)
        del w  # 关闭并写出文件

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "document.pdf", "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            self.export_pdf(path)
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Window()
    win.show()
    sys.exit(app.exec())
