#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
任务管理器 v3 (PyQt6 单文件版)

功能: 任务增删改查 / 优先级 / 截止日期 / 分类标签 / 搜索过滤 / 导出 CSV /
      系统托盘提醒 / 深色主题 / 重复任务 / 提醒弹窗与稍后提醒 / 撤销重做

运行方式:
    pip install PyQt6
    python task_manager.py

数据保存位置: ~/.task_manager/tasks.json   (设置: settings.json)
"""
import calendar
import copy
import csv
import json
import os
import re
import sys
import uuid
from datetime import date, datetime, time, timedelta

from PyQt6.QtCore import QDate, QDateTime, QItemSelectionModel, QPoint, Qt, QTime, QTimer
from PyQt6.QtGui import (
    QAction, QBrush, QColor, QFont, QIcon, QKeySequence, QPainter, QPalette,
    QPen, QPixmap, QPolygon, QShortcut,
)
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit,
    QDateTimeEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMenu, QMessageBox, QPushButton, QSpinBox, QSystemTrayIcon,
    QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

DATA_DIR = os.path.join(os.path.expanduser("~"), ".task_manager")
DATA_FILE = os.path.join(DATA_DIR, "tasks.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

PRIORITIES = ["高", "中", "低"]
THEME_COLORS = {
    False: {"prio": ["#d93025", "#e8a200", "#188038"], "over": "#d93025",
            "tag": "#1a73e8", "grey": "#888888"},
    True: {"prio": ["#ff6b60", "#ffc233", "#5fd68a"], "over": "#ff6b60",
           "tag": "#6cb2ff", "grey": "#808080"},
}
DT_FMT = "yyyy-MM-dd HH:mm"      # Qt 格式
PY_DT_FMT = "%Y-%m-%d %H:%M"     # Python 格式
UNDO_LIMIT = 50

REPEAT_KEYS = ["", "daily", "weekly", "monthly", "yearly"]
REPEAT_LABELS = ["不重复", "按天", "按周", "按月", "按年"]
REPEAT_SUFFIX = ["", " 天", " 周", " 个月", " 年"]
REPEAT_EVERY1 = {"daily": "每天", "weekly": "每周", "monthly": "每月", "yearly": "每年"}
REPEAT_UNIT = {"daily": "天", "weekly": "周", "monthly": "个月", "yearly": "年"}


# ---------------------------------------------------------------- 数据层
def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def _write_json(path, data):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def parse_tags(text):
    """'工作, #紧急，工作' -> ['工作', '紧急']"""
    tags = []
    for p in re.split(r"[,，、;；]", text):
        p = p.strip().lstrip("#＃").strip()
        if p and p not in tags:
            tags.append(p)
    return tags


def load_tasks():
    data = _read_json(DATA_FILE, [])
    tasks = []
    for t in data if isinstance(data, list) else []:
        if not isinstance(t, dict) or not t.get("title"):
            continue
        t.setdefault("id", uuid.uuid4().hex)
        t.setdefault("done", False)
        t.setdefault("priority", 1)
        t.setdefault("due", "")
        t.setdefault("notes", "")
        t.setdefault("tags", [])
        t.setdefault("remind", "")
        t.setdefault("reminded", False)
        t.setdefault("repeat", "")
        t.setdefault("repeat_every", 1)
        t.setdefault("spawned", False)
        t.setdefault("created", date.today().isoformat())
        tasks.append(t)
    return tasks


def load_settings():
    s = {"dark": False, "tray_on_close": True, "popup": True}
    data = _read_json(SETTINGS_FILE, {})
    if isinstance(data, dict):
        s.update({k: data[k] for k in s if k in data})
    return s


# ---------------------------------------------------------------- 重复任务逻辑
def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_interval(d, typ, n):
    if typ == "daily":
        return d + timedelta(days=n)
    if typ == "weekly":
        return d + timedelta(days=7 * n)
    if typ == "monthly":
        return add_months(d, n)
    if typ == "yearly":
        return add_months(d, 12 * n)
    raise ValueError(typ)


def repeat_text(t):
    typ = t.get("repeat")
    if typ not in REPEAT_EVERY1:
        return ""
    n = int(t.get("repeat_every", 1) or 1)
    return REPEAT_EVERY1[typ] if n == 1 else f"每 {n} {REPEAT_UNIT[typ]}"


def make_next_occurrence(t):
    """任务 t 完成时，生成下一次重复任务；不适用则返回 None。会把 t['spawned'] 置 True。"""
    typ = t.get("repeat")
    if typ not in REPEAT_EVERY1 or t.get("spawned"):
        return None
    n = max(1, int(t.get("repeat_every", 1) or 1))
    try:
        if t.get("due"):
            anchor = date.fromisoformat(t["due"])
        elif t.get("remind"):
            anchor = datetime.strptime(t["remind"], PY_DT_FMT).date()
        else:
            return None
        nxt = add_interval(anchor, typ, n)
        guard = 0
        while nxt < date.today() and guard < 5000:  # 补做逾期的重复任务时，跳到今天及以后
            nxt = add_interval(nxt, typ, n)
            guard += 1
        delta = nxt - anchor
        new = copy.deepcopy(t)
        new.update(id=uuid.uuid4().hex, done=False, reminded=False, spawned=False,
                   created=date.today().isoformat())
        if t.get("due"):
            new["due"] = (date.fromisoformat(t["due"]) + delta).isoformat()
        if t.get("remind"):
            new["remind"] = (datetime.strptime(t["remind"], PY_DT_FMT) + delta).strftime(PY_DT_FMT)
    except (ValueError, OverflowError):
        return None
    t["spawned"] = True
    return new


# ---------------------------------------------------------------- 主题 / 图标
def dark_palette():
    p = QPalette()
    R, G = QPalette.ColorRole, QPalette.ColorGroup
    roles = {
        R.Window: (37, 37, 38), R.WindowText: (222, 222, 222),
        R.Base: (30, 30, 30), R.AlternateBase: (44, 44, 47),
        R.ToolTipBase: (50, 50, 52), R.ToolTipText: (230, 230, 230),
        R.Text: (222, 222, 222), R.Button: (56, 56, 60),
        R.ButtonText: (222, 222, 222), R.BrightText: (255, 80, 80),
        R.Link: (108, 178, 255), R.Highlight: (42, 110, 200),
        R.HighlightedText: (255, 255, 255), R.PlaceholderText: (140, 140, 140),
    }
    for role, rgb in roles.items():
        p.setColor(role, QColor(*rgb))
    for role in (R.Text, R.ButtonText, R.WindowText):
        p.setColor(G.Disabled, role, QColor(120, 120, 120))
    return p


def apply_theme(dark):
    app = QApplication.instance()
    app.setPalette(dark_palette() if dark else app.style().standardPalette())


def make_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#2e9e5b"))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    pen = QPen(QColor("white"), 7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygon([QPoint(18, 34), QPoint(28, 44), QPoint(47, 22)]))
    p.end()
    return QIcon(pm)


def short(s, n=14):
    return s if len(s) <= n else s[:n] + "…"


# ---------------------------------------------------------------- 编辑对话框
class TaskDialog(QDialog):
    def __init__(self, parent=None, task=None, all_tags=()):
        super().__init__(parent)
        self.setWindowTitle("编辑任务" if task else "新建任务")
        self.setMinimumWidth(480)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("请输入任务标题")
        self.priority_box = QComboBox()
        self.priority_box.addItems(PRIORITIES)
        self.priority_box.setCurrentIndex(1)

        # 标签
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("用逗号分隔，如：工作, 紧急")
        tag_box = QVBoxLayout()
        tag_box.addWidget(self.tags_edit)
        if all_tags:
            row = QHBoxLayout()
            row.addWidget(QLabel("已有："))
            for tag in list(all_tags)[:8]:
                b = QPushButton("#" + tag)
                b.setFlat(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, t=tag: self._add_tag(t))
                row.addWidget(b)
            row.addStretch(1)
            tag_box.addLayout(row)

        # 截止日期
        self.due_check = QCheckBox("设置截止日期")
        self.due_edit = QDateEdit(QDate.currentDate())
        self.due_edit.setCalendarPopup(True)
        self.due_edit.setDisplayFormat("yyyy-MM-dd")
        self.due_edit.setEnabled(False)
        self.due_check.toggled.connect(self.due_edit.setEnabled)
        due_row = QHBoxLayout()
        due_row.addWidget(self.due_check)
        due_row.addWidget(self.due_edit, 1)

        # 提醒 + 快捷预设
        self.remind_check = QCheckBox("到时提醒")
        self.remind_edit = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.remind_edit.setCalendarPopup(True)
        self.remind_edit.setDisplayFormat(DT_FMT)
        self.remind_edit.setEnabled(False)
        self.remind_check.toggled.connect(self.remind_edit.setEnabled)
        remind_row = QHBoxLayout()
        remind_row.addWidget(self.remind_check)
        remind_row.addWidget(self.remind_edit, 1)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("快捷："))
        for text, fn in (("1 小时后", self._in_one_hour),
                         ("今晚 20:00", lambda: self._at(20)),
                         ("明早 9:00", lambda: self._at(9, tomorrow=True))):
            b = QPushButton(text)
            b.setFlat(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=fn: f())
            preset_row.addWidget(b)
        preset_row.addStretch(1)
        remind_box = QVBoxLayout()
        remind_box.addLayout(remind_row)
        remind_box.addLayout(preset_row)

        # 重复
        self.repeat_box = QComboBox()
        self.repeat_box.addItems(REPEAT_LABELS)
        self.repeat_every = QSpinBox()
        self.repeat_every.setRange(1, 99)
        self.repeat_every.setPrefix("每 ")
        self.repeat_every.setEnabled(False)
        self.repeat_box.currentIndexChanged.connect(self._repeat_changed)
        repeat_row = QHBoxLayout()
        repeat_row.addWidget(self.repeat_box)
        repeat_row.addWidget(self.repeat_every, 1)

        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText("备注（可选）")
        self.notes_edit.setFixedHeight(80)

        form = QFormLayout()
        form.addRow("标题：", self.title_edit)
        form.addRow("优先级：", self.priority_box)
        form.addRow("标签：", tag_box)
        form.addRow("截止：", due_row)
        form.addRow("提醒：", remind_box)
        form.addRow("重复：", repeat_row)
        form.addRow("备注：", self.notes_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        if task:
            self.title_edit.setText(task["title"])
            self.priority_box.setCurrentIndex(task.get("priority", 1))
            self.tags_edit.setText(", ".join(task.get("tags", [])))
            self.notes_edit.setPlainText(task.get("notes", ""))
            d = QDate.fromString(task.get("due", ""), "yyyy-MM-dd")
            if d.isValid():
                self.due_check.setChecked(True)
                self.due_edit.setDate(d)
            dt = QDateTime.fromString(task.get("remind", ""), DT_FMT)
            if dt.isValid():
                self.remind_check.setChecked(True)
                self.remind_edit.setDateTime(dt)
            if task.get("repeat") in REPEAT_KEYS:
                self.repeat_box.setCurrentIndex(REPEAT_KEYS.index(task.get("repeat", "")))
                self.repeat_every.setValue(int(task.get("repeat_every", 1) or 1))

    def _repeat_changed(self, i):
        self.repeat_every.setEnabled(i > 0)
        self.repeat_every.setSuffix(REPEAT_SUFFIX[i])

    def _set_remind(self, dt):
        self.remind_check.setChecked(True)
        self.remind_edit.setDateTime(dt)

    def _in_one_hour(self):
        self._set_remind(QDateTime.currentDateTime().addSecs(3600))

    def _at(self, hour, tomorrow=False):
        d = QDate.currentDate()
        dt = QDateTime(d, QTime(hour, 0))
        if tomorrow or dt <= QDateTime.currentDateTime():
            dt = dt.addDays(1)
        self._set_remind(dt)

    def _add_tag(self, tag):
        tags = parse_tags(self.tags_edit.text())
        if tag not in tags:
            tags.append(tag)
        self.tags_edit.setText(", ".join(tags))

    def _accept(self):
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "提示", "任务标题不能为空")
            return
        if self.repeat_box.currentIndex() > 0 and not (
                self.due_check.isChecked() or self.remind_check.isChecked()):
            QMessageBox.warning(self, "提示", "重复任务需要设置截止日期或提醒时间，\n否则无法计算下一次。")
            return
        self.accept()

    def values(self):
        ri = self.repeat_box.currentIndex()
        return {
            "title": self.title_edit.text().strip(),
            "priority": self.priority_box.currentIndex(),
            "tags": parse_tags(self.tags_edit.text()),
            "due": self.due_edit.date().toString("yyyy-MM-dd") if self.due_check.isChecked() else "",
            "remind": self.remind_edit.dateTime().toString(DT_FMT) if self.remind_check.isChecked() else "",
            "repeat": REPEAT_KEYS[ri],
            "repeat_every": self.repeat_every.value() if ri else 1,
            "notes": self.notes_edit.toPlainText().strip(),
        }


# ---------------------------------------------------------------- 提醒弹窗
class ReminderDialog(QDialog):
    SNOOZES = [("5 分钟后", 5), ("15 分钟后", 15), ("30 分钟后", 30),
               ("1 小时后", 60), ("3 小时后", 180), ("明天 9:00", None)]

    def __init__(self, parent, tasks):
        super().__init__(parent)
        self.setWindowTitle("⏰ 任务提醒")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setMinimumWidth(460)
        self.action = None        # ("snooze", 分钟或None) / ("done", None)
        self.selected_ids = []

        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for t in tasks:
            extra = f"    ⏰ {t.get('remind', '')}"
            if t.get("due"):
                extra += f"  · 截止 {t['due']}"
            it = QListWidgetItem(t["title"] + extra)
            it.setData(Qt.ItemDataRole.UserRole, t["id"])
            self.list.addItem(it)
        self.list.selectAll()

        snooze = QPushButton("稍后提醒 ▾")
        menu = QMenu(self)
        for label, mins in self.SNOOZES:
            menu.addAction(label, lambda checked=False, m=mins: self._choose(("snooze", m)))
        snooze.setMenu(menu)
        self._menu = menu
        done = QPushButton("✔ 标记完成")
        done.clicked.connect(lambda: self._choose(("done", None)))
        close = QPushButton("知道了")
        close.setDefault(True)
        close.clicked.connect(self.reject)

        row = QHBoxLayout()
        row.addWidget(snooze)
        row.addWidget(done)
        row.addStretch(1)
        row.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"有 {len(tasks)} 个任务到点了（对所选任务操作，默认全选）："))
        lay.addWidget(self.list)
        lay.addLayout(row)

    def _choose(self, action):
        items = self.list.selectedItems() or [self.list.item(i) for i in range(self.list.count())]
        self.selected_ids = [i.data(Qt.ItemDataRole.UserRole) for i in items]
        self.action = action
        self.accept()


# ---------------------------------------------------------------- 主窗口
class MainWindow(QMainWindow):
    COLS = ["完成", "任务", "标签", "优先级", "截止日期", "提醒", "重复", "备注"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("任务管理器")
        self.setWindowIcon(make_icon())
        self.resize(1150, 620)
        self.tasks = load_tasks()
        self.settings = load_settings()
        self.shown_tasks = []
        self.undo_stack, self.redo_stack = [], []
        self.really_quit = False
        self.tray_tip_shown = False
        self._reminder_open = False
        self._toast_ids = []

        self._build_ui()
        self._build_menu()
        self._build_tray()
        apply_theme(self.settings["dark"])
        self.refresh()
        self.update_undo_actions()

        # 提醒定时器：每 30 秒检查一次
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_reminders)
        self.timer.start(30_000)
        QTimer.singleShot(1500, self.check_reminders)
        QTimer.singleShot(4000, self.startup_digest)

    # ---------------- UI 构建
    def _build_ui(self):
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍 搜索标题、标签或备注…")
        self.search.setClearButtonEnabled(True)
        self.status_filter = QComboBox()
        self.status_filter.addItems(["全部", "未完成", "已完成", "已逾期"])
        self.prio_filter = QComboBox()
        self.prio_filter.addItems(["所有优先级"] + [f"{p}优先级" for p in PRIORITIES])
        self.tag_filter = QComboBox()
        self.tag_filter.addItem("所有标签")
        self.tag_filter.setMinimumWidth(110)

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.status_filter)
        top.addWidget(self.prio_filter)
        top.addWidget(self.tag_filter)

        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        for c in range(len(self.COLS)):
            hh.setSectionResizeMode(
                c, QHeaderView.ResizeMode.Stretch if c in (1, 7)
                else QHeaderView.ResizeMode.ResizeToContents)

        self.btn_add = QPushButton("＋ 新建任务")
        self.btn_edit = QPushButton("编辑")
        self.btn_del = QPushButton("删除")
        self.btn_clear = QPushButton("清除已完成")
        self.btn_undo = QPushButton("↶ 撤销")
        self.btn_redo = QPushButton("↷ 重做")
        self.btn_export = QPushButton("导出 CSV ▾")
        self.export_menu = QMenu(self)
        self.export_menu.addAction("导出全部任务…", lambda: self.export_csv(False))
        self.export_menu.addAction("仅导出当前筛选结果…", lambda: self.export_csv(True))
        self.btn_export.setMenu(self.export_menu)
        self.stats = QLabel()

        btns = QHBoxLayout()
        for b in (self.btn_add, self.btn_edit, self.btn_del, self.btn_clear,
                  self.btn_undo, self.btn_redo, self.btn_export):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(self.stats)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.addLayout(top)
        lay.addWidget(self.table, 1)
        lay.addLayout(btns)
        self.setCentralWidget(central)
        self.setStyleSheet("QPushButton { padding: 6px 14px; } QTableWidget::item { padding: 4px; }")

        self.btn_add.clicked.connect(self.add_task)
        self.btn_edit.clicked.connect(self.edit_task)
        self.btn_del.clicked.connect(self.delete_tasks)
        self.btn_clear.clicked.connect(self.clear_done)
        self.btn_undo.clicked.connect(self.undo)
        self.btn_redo.clicked.connect(self.redo)
        self.table.itemChanged.connect(self.on_item_changed)
        self.table.itemDoubleClicked.connect(lambda it: it.column() != 0 and self.edit_task())
        self.search.textChanged.connect(self.refresh)
        for cb in (self.status_filter, self.prio_filter, self.tag_filter):
            cb.currentIndexChanged.connect(self.refresh)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.add_task)
        QShortcut(QKeySequence("Delete"), self.table, activated=self.delete_tasks)
        QShortcut(QKeySequence("Return"), self.table, activated=self.edit_task)

    def _build_menu(self):
        mb = self.menuBar()
        m_file = mb.addMenu("文件(&F)")
        m_file.addAction("导出全部任务为 CSV…", lambda: self.export_csv(False))
        m_file.addAction("导出当前筛选结果为 CSV…", lambda: self.export_csv(True))
        m_file.addSeparator()
        m_file.addAction("退出(&Q)", QKeySequence("Ctrl+Q"), self.quit_app)

        m_edit = mb.addMenu("编辑(&E)")
        self.act_undo = QAction("撤销", self)
        self.act_undo.setShortcut(QKeySequence("Ctrl+Z"))
        self.act_undo.triggered.connect(self.undo)
        self.act_redo = QAction("重做", self)
        self.act_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        self.act_redo.triggered.connect(self.redo)
        m_edit.addAction(self.act_undo)
        m_edit.addAction(self.act_redo)

        m_view = mb.addMenu("视图(&V)")
        self.act_dark = QAction("深色主题", self, checkable=True)
        self.act_dark.setChecked(self.settings["dark"])
        self.act_dark.toggled.connect(self.toggle_dark)
        m_view.addAction(self.act_dark)
        self.act_tray = QAction("关闭窗口时最小化到托盘", self, checkable=True)
        self.act_tray.setChecked(self.settings["tray_on_close"])
        self.act_tray.toggled.connect(lambda on: self._set_setting("tray_on_close", on))
        m_view.addAction(self.act_tray)
        self.act_popup = QAction("提醒时弹出窗口（可稍后提醒）", self, checkable=True)
        self.act_popup.setChecked(self.settings["popup"])
        self.act_popup.toggled.connect(lambda on: self._set_setting("popup", on))
        m_view.addAction(self.act_popup)

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.act_tray.setEnabled(False)
            return
        QApplication.setQuitOnLastWindowClosed(False)
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip("任务管理器")
        self.tray_menu = QMenu()
        self.tray_menu.addAction("显示主窗口", self.show_window)
        self.tray_menu.addAction("新建任务", lambda: (self.show_window(), self.add_task()))
        self.tray_menu.addSeparator()
        self.tray_menu.addAction("退出", self.quit_app)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_toast_clicked)
        self.tray.show()

    # ---------------- 设置 / 主题 / 托盘
    def _set_setting(self, key, value):
        self.settings[key] = value
        _write_json(SETTINGS_FILE, self.settings)

    def toggle_dark(self, on):
        self._set_setting("dark", on)
        apply_theme(on)
        self.refresh()

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and not self.isMinimized():
                self.hide()
            else:
                self.show_window()

    def _on_toast_clicked(self):
        self.show_window()
        pending = [t for t in self.tasks if t["id"] in self._toast_ids and not t["done"]]
        if pending:
            QTimer.singleShot(0, lambda: self.show_reminder_dialog(pending))

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self.really_quit = True
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        if (not self.really_quit and self.tray and self.tray.isVisible()
                and self.settings["tray_on_close"]):
            event.ignore()
            self.hide()
            if not self.tray_tip_shown:
                self.tray_tip_shown = True
                self.tray.showMessage("任务管理器", "程序仍在后台运行，到点会提醒你。右键托盘图标可退出。",
                                      QSystemTrayIcon.MessageIcon.Information, 4000)
        else:
            event.accept()
            self.quit_app()

    # ---------------- 撤销 / 重做
    def push_undo(self, label):
        self.undo_stack.append((label, copy.deepcopy(self.tasks)))
        del self.undo_stack[:-UNDO_LIMIT]
        self.redo_stack.clear()
        self.update_undo_actions()

    def update_undo_actions(self):
        for stack, act, btn, name in ((self.undo_stack, self.act_undo, self.btn_undo, "撤销"),
                                      (self.redo_stack, self.act_redo, self.btn_redo, "重做")):
            label = stack[-1][0] if stack else None
            act.setEnabled(bool(stack))
            btn.setEnabled(bool(stack))
            act.setText(f"{name}：{label}" if label else name)
            btn.setToolTip(f"{name}：{label}" if label else f"没有可{name}的操作")

    def _restore(self, snapshot):
        # 保留"已提醒"状态，避免撤销后已弹过的提醒再次触发
        cur = {t["id"]: t for t in self.tasks}
        for t in snapshot:
            c = cur.get(t["id"])
            if c and c.get("remind") == t.get("remind") and c.get("reminded"):
                t["reminded"] = True
        self.tasks = snapshot
        self.persist()
        self.refresh()
        self.update_undo_actions()

    def undo(self):
        if not self.undo_stack:
            return
        label, snap = self.undo_stack.pop()
        self.redo_stack.append((label, copy.deepcopy(self.tasks)))
        self._restore(snap)
        self.statusBar().showMessage(f"已撤销：{label}", 5000)

    def redo(self):
        if not self.redo_stack:
            return
        label, snap = self.redo_stack.pop()
        self.undo_stack.append((label, copy.deepcopy(self.tasks)))
        self._restore(snap)
        self.statusBar().showMessage(f"已重做：{label}", 5000)

    # ---------------- 提醒
    def notify(self, title, msg):
        if self.tray and self.tray.isVisible():
            self.tray.showMessage(title, msg, QSystemTrayIcon.MessageIcon.Information, 10_000)
        else:  # 无托盘时退化为弹窗
            QApplication.alert(self)
            QMessageBox.information(self, title, msg)

    def check_reminders(self):
        if self._reminder_open:
            return
        now = datetime.now().strftime(PY_DT_FMT)
        due = [t for t in self.tasks
               if not t["done"] and t.get("remind") and not t.get("reminded") and t["remind"] <= now]
        if not due:
            return
        for t in due:
            t["reminded"] = True
        self.persist()
        self.refresh()
        self._toast_ids = [t["id"] for t in due]
        tray_ok = bool(self.tray and self.tray.isVisible())
        if self.settings["popup"] or not tray_ok:
            QApplication.alert(self)
            self.show_reminder_dialog(due)
        else:
            if len(due) == 1:
                self.notify("⏰ 任务提醒", due[0]["title"])
            else:
                lines = "\n".join("• " + t["title"] for t in due[:5])
                more = f"\n…等共 {len(due)} 项" if len(due) > 5 else ""
                self.notify(f"⏰ {len(due)} 个任务提醒（点击处理）", lines + more)

    def show_reminder_dialog(self, tasks):
        if self._reminder_open or not tasks:
            return
        self._reminder_open = True
        try:
            dlg = ReminderDialog(self, tasks)
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            dlg.exec()
            action, ids = dlg.action, dlg.selected_ids
        finally:
            self._reminder_open = False
        if action:
            self.apply_reminder_action(action, ids)

    def apply_reminder_action(self, action, ids):
        sel = [t for t in self.tasks if t["id"] in ids]
        if not sel:
            return
        kind, mins = action
        if kind == "snooze":
            self.push_undo(f"稍后提醒 {len(sel)} 个任务")
            if mins is None:
                when = datetime.combine(date.today() + timedelta(days=1), time(9, 0))
            else:
                when = datetime.now() + timedelta(minutes=mins)
            for t in sel:
                t["remind"] = when.strftime(PY_DT_FMT)
                t["reminded"] = False
            msg = f"已推迟到 {when.strftime(PY_DT_FMT)} 再提醒"
        else:
            self.push_undo(f"完成 {len(sel)} 个任务")
            spawned = 0
            for t in sel:
                spawned += self.set_done(t, True)
            msg = f"已完成 {len(sel)} 个任务" + (f"，并生成 {spawned} 个下一次重复任务" if spawned else "")
        self.persist()
        self.refresh()
        self.statusBar().showMessage(msg, 6000)

    def startup_digest(self):
        today = date.today().isoformat()
        today_n = sum(1 for t in self.tasks if not t["done"] and t.get("due") == today)
        over_n = sum(1 for t in self.tasks if self.is_overdue(t))
        if today_n or over_n:
            self._toast_ids = []
            self.notify("📋 今日任务概览", f"今天到期 {today_n} 项，已逾期 {over_n} 项")

    # ---------------- 工具
    @staticmethod
    def is_overdue(t):
        return bool(t.get("due")) and not t["done"] and t["due"] < date.today().isoformat()

    def find(self, tid):
        return next((t for t in self.tasks if t["id"] == tid), None)

    def selected_ids(self):
        rows = {i.row() for i in self.table.selectedItems()}
        return [self.table.item(r, 1).data(Qt.ItemDataRole.UserRole) for r in sorted(rows)]

    def all_tags(self):
        return sorted({tag for t in self.tasks for tag in t.get("tags", [])})

    def persist(self):
        if not _write_json(DATA_FILE, self.tasks):
            QMessageBox.critical(self, "错误", f"无法保存数据到\n{DATA_FILE}")

    def set_done(self, t, done):
        """设置完成状态；完成重复任务时自动追加下一次。返回新生成的任务数(0/1)。"""
        t["done"] = done
        if done:
            nxt = make_next_occurrence(t)
            if nxt:
                self.tasks.append(nxt)
                return 1
        return 0

    # ---------------- 刷新表格
    def _refresh_tag_filter(self):
        cur = self.tag_filter.currentText()
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        self.tag_filter.addItem("所有标签")
        self.tag_filter.addItems(self.all_tags())
        idx = self.tag_filter.findText(cur)
        self.tag_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.tag_filter.blockSignals(False)

    def refresh(self):
        keep = set(self.selected_ids()) if self.table.rowCount() else set()
        scroll = self.table.verticalScrollBar().value()
        self._refresh_tag_filter()
        colors = THEME_COLORS[self.settings["dark"]]
        kw = self.search.text().strip().lower()
        sf = self.status_filter.currentIndex()
        pf = self.prio_filter.currentIndex() - 1
        tag_sel = self.tag_filter.currentText() if self.tag_filter.currentIndex() > 0 else None

        def ok(t):
            if kw and kw not in t["title"].lower() and kw not in t.get("notes", "").lower() \
                    and not any(kw in x.lower() for x in t.get("tags", [])):
                return False
            if sf == 1 and t["done"]:
                return False
            if sf == 2 and not t["done"]:
                return False
            if sf == 3 and not self.is_overdue(t):
                return False
            if pf >= 0 and t.get("priority", 1) != pf:
                return False
            if tag_sel and tag_sel not in t.get("tags", []):
                return False
            return True

        shown = sorted(
            (t for t in self.tasks if ok(t)),
            key=lambda t: (t["done"], t.get("due") or "9999-99-99", t.get("priority", 1)))
        self.shown_tasks = shown

        self.table.blockSignals(True)
        self.table.setRowCount(len(shown))
        for r, t in enumerate(shown):
            done, overdue = t["done"], self.is_overdue(t)
            prio = t.get("priority", 1)
            remind = t.get("remind", "")
            remind_text = f"{'✔' if t.get('reminded') else '⏰'} {remind}" if remind else "—"
            rep = repeat_text(t)
            cells = [
                QTableWidgetItem(),
                QTableWidgetItem(t["title"]),
                QTableWidgetItem("  ".join("#" + x for x in t.get("tags", []))),
                QTableWidgetItem(PRIORITIES[prio]),
                QTableWidgetItem(t.get("due") or "—"),
                QTableWidgetItem(remind_text),
                QTableWidgetItem(f"🔁 {rep}" if rep else "—"),
                QTableWidgetItem(t.get("notes", "").replace("\n", " ")),
            ]
            cells[0].setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled
                              | Qt.ItemFlag.ItemIsSelectable)
            cells[0].setCheckState(Qt.CheckState.Checked if done else Qt.CheckState.Unchecked)
            cells[1].setData(Qt.ItemDataRole.UserRole, t["id"])
            cells[7].setToolTip(t.get("notes", ""))
            for c, item in enumerate(cells):
                f = QFont(item.font())
                color = None
                if c == 2:
                    color = colors["tag"]
                elif c == 3:
                    color = colors["prio"][prio]
                    f.setBold(not done)
                if overdue and c in (1, 4):
                    color = colors["over"]
                if done:
                    f.setStrikeOut(True)
                    if c != 0:
                        color = colors["grey"]
                if color:
                    item.setForeground(QBrush(QColor(color)))
                if c in (3, 4, 5, 6):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setFont(f)
                self.table.setItem(r, c, item)
        self.table.blockSignals(False)

        # 恢复选中行与滚动位置
        if keep:
            sm, model = self.table.selectionModel(), self.table.model()
            flags = QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows
            for r, t in enumerate(shown):
                if t["id"] in keep:
                    sm.select(model.index(r, 0), flags)
        self.table.verticalScrollBar().setValue(scroll)

        total = len(self.tasks)
        done_n = sum(t["done"] for t in self.tasks)
        over_n = sum(self.is_overdue(t) for t in self.tasks)
        self.stats.setText(f"共 {total} 项 | 已完成 {done_n} | 未完成 {total - done_n} | 逾期 {over_n}")

    # ---------------- 操作
    def on_item_changed(self, item):
        if item.column() != 0:
            return
        t = self.find(self.table.item(item.row(), 1).data(Qt.ItemDataRole.UserRole))
        if not t:
            return
        done = item.checkState() == Qt.CheckState.Checked
        self.push_undo(("完成：" if done else "取消完成：") + short(t["title"]))
        spawned = self.set_done(t, done)
        self.persist()
        if spawned:
            nxt = self.tasks[-1]
            self.statusBar().showMessage(
                f"已生成下一次重复任务（{nxt.get('due') or nxt.get('remind')}），Ctrl+Z 可撤销", 6000)
        QTimer.singleShot(0, self.refresh)

    def add_task(self):
        dlg = TaskDialog(self, all_tags=self.all_tags())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.push_undo("新建任务")
            t = dlg.values()
            t.update(id=uuid.uuid4().hex, done=False, reminded=False, spawned=False,
                     created=date.today().isoformat())
            self.tasks.append(t)
            self.persist()
            self.refresh()

    def edit_task(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            QMessageBox.information(self, "提示", "请先选择一个任务" if not ids else "一次只能编辑一个任务")
            return
        t = self.find(ids[0])
        dlg = TaskDialog(self, t, self.all_tags())
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.push_undo("编辑：" + short(t["title"]))
            new = dlg.values()
            if new["remind"] != t.get("remind"):
                t["reminded"] = False  # 修改提醒时间后重新提醒
            t.update(new)
            self.persist()
            self.refresh()

    def delete_tasks(self):
        ids = self.selected_ids()
        if not ids:
            return
        self.push_undo(f"删除 {len(ids)} 个任务")
        self.tasks = [t for t in self.tasks if t["id"] not in ids]
        self.persist()
        self.refresh()
        self.statusBar().showMessage(f"已删除 {len(ids)} 个任务，Ctrl+Z 可撤销", 6000)

    def clear_done(self):
        n = sum(t["done"] for t in self.tasks)
        if not n:
            QMessageBox.information(self, "提示", "没有已完成的任务")
            return
        self.push_undo(f"清除 {n} 个已完成任务")
        self.tasks = [t for t in self.tasks if not t["done"]]
        self.persist()
        self.refresh()
        self.statusBar().showMessage(f"已清除 {n} 个已完成任务，Ctrl+Z 可撤销", 6000)

    # ---------------- 导出 CSV
    def export_csv(self, current_only):
        rows = self.shown_tasks if current_only else self.tasks
        if not rows:
            QMessageBox.information(self, "提示", "没有可导出的任务")
            return
        default = os.path.join(os.path.expanduser("~"), f"tasks_{date.today().isoformat()}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "导出 CSV", default, "CSV 文件 (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            # utf-8-sig: 带 BOM，Excel 直接打开中文不乱码
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["标题", "状态", "优先级", "标签", "截止日期", "提醒时间", "重复", "备注", "创建日期"])
                for t in rows:
                    w.writerow([
                        t["title"], "已完成" if t["done"] else ("已逾期" if self.is_overdue(t) else "未完成"),
                        PRIORITIES[t.get("priority", 1)], ",".join(t.get("tags", [])),
                        t.get("due", ""), t.get("remind", ""), repeat_text(t),
                        t.get("notes", ""), t.get("created", ""),
                    ])
        except OSError as e:
            QMessageBox.critical(self, "导出失败", str(e))
            return
        self.statusBar().showMessage(f"已导出 {len(rows)} 条任务到 {path}", 8000)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
