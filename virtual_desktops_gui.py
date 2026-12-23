#!/usr/bin/env python3
"""Licht Qt-venster om virtuele desktops te beheren."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QSystemTrayIcon,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from activity_tracker import DEFAULT_INTERVAL as ACTIVITY_INTERVAL
from activity_tracker import Tracker
import cleanup
import gather
import opruimen
import screens
from opruimen import Candidate, Survey
from parking import ParkCandidate, ParkResult, RestoreResult, close_windows
from parking_store import ParkedDesktop, list_parked, mark_restored
from process_info import (
    MemoryReport,
    format_bytes,
    format_shared,
    format_window_memory,
)
from reopen_rules import looks_unsaved
from app_log import append_line as append_log_line
from single_instance import SHOWN, SILENT, SingleInstance
import texts
from texts import t
from virtual_desktops import (
    Desktop,
    DesktopManager,
    PersistentPowerShellRunner,
    VirtualDesktopError,
    WindowInfo,
    desktop_with_name,
    desktops_from_registry,
    format_window_line,
    load_layout_names,
    load_switcher_position,
    parse_desktop_name,
    resolve_move_target_name,
    save_language,
    save_layout_names,
    save_switcher_position,
    version_label,
)
from window_preview import (
    OpenWindow,
    capture_window,
    list_open_windows,
    sort_by_desktop,
    window_icon,
)
from window_chrome import (
    RestoreButtonHook,
    default_switcher_origin,
    place_popup,
    restore_button_screen_rect,
    scale_physical_rect_to_logical,
    scale_physical_to_logical,
    win32_physical_to_logical,
    window_title,
)

STYLESHEET = """
QWidget#shell {
    background: #f3f5f2;
    color: #1e2a24;
    font-family: "Segoe UI", "Segoe UI Variable", sans-serif;
    font-size: 13px;
}
QLabel#title {
    font-size: 22px;
    font-weight: 650;
    letter-spacing: -0.4px;
    color: #16342b;
}
QLabel#statusChip, QLabel#statusChipWarn {
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#statusChip {
    background: #d3e6dc;
    color: #16342b;
}
QLabel#statusChipWarn {
    background: #f3e0c8;
    color: #6b3a10;
}
QLineEdit {
    background: #ffffff;
    border: 1px solid #d7e0d9;
    border-radius: 8px;
    padding: 8px 10px;
    selection-background-color: #1f7a63;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #c9d4cc;
    border-radius: 8px;
    padding: 8px 14px;
}
QPushButton:hover { background: #eef3ef; }
QPushButton:disabled { color: #8a9a91; background: #eef1ee; }
QPushButton#primary {
    background: #1f7a63;
    border-color: #1f7a63;
    color: #ffffff;
    font-weight: 650;
}
QPushButton#primary:hover { background: #196a55; }
QPushButton#primary:disabled {
    background: #9bb8ae;
    border-color: #9bb8ae;
    color: #f3f5f2;
}
QTextEdit, QListWidget {
    background: #ffffff;
    border: 1px solid #d7e0d9;
    border-radius: 8px;
    color: #4a5c53;
    font-size: 12px;
}
QTextEdit {
    font-family: Consolas, "Cascadia Mono", monospace;
}
QListWidget::item { padding: 6px 8px; }
QListWidget::item:selected {
    background: #e4eee8;
    color: #16342b;
}
QLabel#kicker {
    font-size: 11px;
    font-weight: 650;
    letter-spacing: 0.08em;
    color: #6b7c72;
}
QFrame#card {
    background: #ffffff;
    border: 1px solid #dde5df;
    border-radius: 12px;
}
QWidget#sheet, QScrollArea#desktopScroll {
    background: transparent;
    border: none;
}
QPushButton#compact {
    padding: 4px 10px;
}
QLabel#rowNumber { color: #6b7c72; }
QListWidget#windowList {
    background: transparent;
    border: none;
    padding: 0;
}
QListWidget#windowList::item {
    padding: 8px 10px;
    border-radius: 6px;
}
QListWidget#windowList::item:hover { background: #f3f7f4; }
QLabel#emptyHint { color: #6b7c72; padding: 12px; }
QLabel#popupTitle {
    font-weight: 650;
    color: #16342b;
}
QWidget#movePopup {
    background: transparent;
    color: #1e2a24;
    font-family: "Segoe UI", "Segoe UI Variable", sans-serif;
    font-size: 13px;
}
QPushButton#desktopChoice {
    text-align: left;
    padding: 8px 10px;
    background: #ffffff;
}
QPushButton#desktopChoice:hover {
    background: #e4eee8;
    border-color: #1f7a63;
}
QPushButton#switcherChip {
    background: #ffffff;
    border: 1px solid #d7e0d9;
    border-radius: 14px;
    padding: 4px 12px;
    color: #1e2a24;
}
QPushButton#switcherChip:hover {
    background: #eef3ef;
    border-color: #1f7a63;
}
QPushButton#switcherChipCurrent {
    background: #1f7a63;
    border: 1px solid #196a55;
    color: #ffffff;
    font-weight: 650;
    border-radius: 14px;
    padding: 4px 12px;
}
QPushButton#switcherChipCurrent:hover { background: #196a55; }
QPushButton#layoutChip {
    background: #ffffff;
    border: 1px solid #d7e0d9;
    border-radius: 14px;
    padding: 4px 12px;
    color: #1e2a24;
}
QPushButton#layoutChip:hover {
    background: #eef3ef;
    border-color: #1f7a63;
}
QPushButton#layoutChipSelected {
    background: #1f7a63;
    border: 1px solid #196a55;
    color: #ffffff;
    font-weight: 650;
    border-radius: 14px;
    padding: 4px 12px;
}
QPushButton#layoutChipSelected:hover { background: #196a55; }
QPushButton#switcherClose {
    background: transparent;
    border: none;
    border-radius: 11px;
    padding: 0;
    color: #6b7c72;
    font-size: 14px;
    font-weight: 650;
}
QPushButton#switcherClose:hover {
    background: #e4eee8;
    color: #16342b;
}
QToolButton#windowTile {
    background: #ffffff;
    border: 1px solid #d7e0d9;
    border-radius: 8px;
    padding: 8px;
    color: #1e2a24;
}
QToolButton#windowTile:hover { background: #eef3ef; }
QToolButton#windowTile:focus { border-color: #1f7a63; }
QToolButton#windowTile:checked {
    background: #d3e6dc;
    border: 3px solid #1f7a63;
    padding: 6px;
}
QLabel#summary { color: #3d5248; }
QSplitter::handle { background: transparent; }
QWidget#desktopRow {
    background: #f8faf7;
    border: 1px solid #d7e0d9;
    border-radius: 8px;
}
QWidget#desktopRowCurrent {
    background: #e4eee8;
    border: 1px solid #1f7a63;
    border-radius: 8px;
}
QLabel#visibleChip {
    background: #dceae3;
    color: #2f5a4a;
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#rowMemory { color: #3d5248; font-size: 12px; }
QLabel#sharedMemory { color: #6b7c72; font-size: 12px; padding: 4px 2px; }
QLabel#parkNote {
    font-size: 20px;
    font-weight: 650;
    color: #16342b;
    background: #e4eee8;
    border-radius: 10px;
    padding: 14px 16px;
}
QLabel#parkQuestion { font-size: 15px; font-weight: 600; color: #16342b; }
"""


ICON_BASE_SIZE = 64


def render_icon_pixmap(size: int = ICON_BASE_SIZE) -> QPixmap:
    """Three stacked desktops, drawn on a size x size canvas."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / ICON_BASE_SIZE, size / ICON_BASE_SIZE)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#7fbfa8"))
    painter.drawRoundedRect(10, 8, 40, 28, 6, 6)
    painter.setBrush(QColor("#4a9e84"))
    painter.drawRoundedRect(16, 16, 40, 28, 6, 6)
    painter.setBrush(QColor("#1f7a63"))
    painter.drawRoundedRect(22, 24, 40, 28, 6, 6)
    painter.end()
    return pixmap


def _tray_icon() -> QIcon:
    return QIcon(render_icon_pixmap())


def bind_desktop(callback, desktop: Desktop):
    """Bind a desktop to a Qt slot, ignoring extra signal args such as clicked(bool)."""

    def _bound(*_args, **_kwargs):
        return callback(desktop)

    return _bound


class FlowLayout(QLayout):
    def __init__(self, parent: QWidget | None = None, spacing: int = 6) -> None:
        super().__init__(parent)
        self._items: list = []
        self.setSpacing(spacing)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        width = 0
        height = 0
        space = self.spacing()
        for index, item in enumerate(self._items):
            hint = item.sizeHint()
            width += hint.width()
            if index:
                width += space
            height = max(height, hint.height())
        margins = self.contentsMargins()
        return QSize(
            width + margins.left() + margins.right(),
            height + margins.top() + margins.bottom(),
        )

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        x = rect.x()
        y = rect.y()
        line_height = 0
        space = self.spacing()
        right_edge = rect.x() + rect.width()
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + space
            if line_height > 0 and next_x - space > right_edge and rect.width() > 0:
                x = rect.x()
                y = y + line_height + space
                next_x = x + hint.width() + space
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y()


class LayoutChipStrip(QWidget):
    """Wraps layout names as selectable chips so the list does not need a scrollbar."""

    name_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._flow = FlowLayout(self, spacing=6)
        self._names: list[str] = []
        self._selected = -1
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

    def set_names(self, names: list[str], selected: int = -1) -> None:
        while self._flow.count():
            item = self._flow.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._names = list(names)
        self._selected = selected
        for index, name in enumerate(names):
            chip = QPushButton(name)
            chip.setObjectName(
                "layoutChipSelected" if index == selected else "layoutChip"
            )
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.clicked.connect(
                lambda _checked=False, item_index=index: self._choose(item_index)
            )
            self._flow.addWidget(chip)

    def _choose(self, index: int) -> None:
        self.set_names(self._names, selected=index)
        self.name_selected.emit(index)


# Ruimteschaal van het hoofdscherm: alle marges en tussenruimtes komen hieruit,
# zodat blokken overal even ver uit elkaar staan.
GAP_S = 8
GAP_M = 12
GAP_L = 16
GAP_XL = 20
CARD_HEADER_HEIGHT = 28


def _card(title: str, action: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Een witte kaart met een kop van vaste hoogte, en de layout voor de inhoud.

    De vaste kophoogte houdt de koppen van naast elkaar staande kaarten op één
    lijn, ook als maar één van beide een knop in zijn kop heeft.
    """
    card = QFrame()
    card.setObjectName("card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(GAP_L, GAP_M, GAP_L, GAP_M)
    layout.setSpacing(GAP_S)
    header = QWidget()
    header.setFixedHeight(CARD_HEADER_HEIGHT)
    header_layout = QHBoxLayout(header)
    header_layout.setContentsMargins(0, 0, 0, 0)
    header_layout.setSpacing(GAP_S)
    kicker = QLabel(title)
    kicker.setObjectName("kicker")
    header_layout.addWidget(kicker)
    header_layout.addStretch()
    if action is not None:
        header_layout.addWidget(action)
    layout.addWidget(header)
    return card, layout


# Zo lang wacht het afsluiten samen op lopende achtergrondtaken.
TEARDOWN_WAIT_MS = 10_000


class TaskWorker(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None) -> None:
        super().__init__(parent)
        self._fn = fn
        # Het opruimen aan finished hangen, niet aan het resultaat. finished_ok
        # wordt nog vanuit run() gestuurd, dus op dat moment draait de thread
        # nog; finished gaat pas af nadat run() is teruggekeerd. Een QThread
        # vernietigen terwijl hij draait is voor Qt fataal — dat gaf 14 crashes
        # in 30 dagen (0xC0000409 in Qt6Core.dll), zonder enig spoor in app.log
        # omdat het proces meteen weg was.
        self.finished.connect(self.deleteLater)

    def run(self) -> None:
        try:
            self.finished_ok.emit(self._fn())
        except Exception as error:  # noqa: BLE001 — thread boundary
            self.failed.emit(str(error))


class DesktopRow(QWidget):
    def __init__(
        self,
        desktop: Desktop,
        *,
        selected: bool,
        on_select,
        on_switch,
        on_rename,
        on_remove,
        on_park=None,
        memory_text: str = "",
    ) -> None:
        super().__init__()
        self._on_select = on_select
        self.setObjectName("desktopRowCurrent" if desktop.visible else "desktopRow")
        # Zonder dit tekent Qt de achtergrond en rand uit de stylesheet niet voor
        # een eigen QWidget-klasse, en valt de zichtbare desktop niet op.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        if selected and not desktop.visible:
            self.setStyleSheet("#desktopRow { background: #eef6f2; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(GAP_M, GAP_S, GAP_S, GAP_S)
        row.setSpacing(GAP_S)
        number = QLabel(str(desktop.number))
        number.setObjectName("rowNumber")
        number.setFixedWidth(20)
        name = QLabel(desktop.name or t("desktop.fallback", number=desktop.number))
        row.addWidget(number)
        row.addWidget(name, stretch=1)
        if desktop.visible:
            chip = QLabel(t("desktop.visible"))
            chip.setObjectName("visibleChip")
            row.addWidget(chip)
        if memory_text:
            memory = QLabel(memory_text)
            memory.setObjectName("rowMemory")
            memory.setToolTip(
                t("row.memory_tip")
            )
            row.addWidget(memory)
        switch_button = QPushButton(t("row.switch"))
        switch_button.clicked.connect(lambda _checked=False: on_switch())
        # Hernoemen en verwijderen zitten achter "Meer": ze zijn zeldzaam, en
        # met Parkeren erbij paste de rij niet meer in de kaart.
        more_button = QPushButton(t("row.more"))
        more_button.setToolTip(t("row.more_tip"))
        more_menu = QMenu(more_button)
        self.rename_action = more_menu.addAction(t("row.rename"))
        self.rename_action.triggered.connect(lambda _checked=False: on_rename())
        self.remove_action = more_menu.addAction(t("row.remove"))
        self.remove_action.triggered.connect(lambda _checked=False: on_remove())
        more_button.setMenu(more_menu)
        buttons = [switch_button, more_button]
        if on_park is not None:
            park_button = QPushButton(t("park.action"))
            park_button.setToolTip(
                t("row.park_tip")
            )
            park_button.clicked.connect(lambda _checked=False: on_park())
            buttons.insert(1, park_button)
        for button in buttons:
            button.setObjectName("compact")
            row.addWidget(button)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._on_select()
        super().mousePressEvent(event)


class MoveToDesktopPopup(QWidget):
    desktop_chosen = Signal(object)
    create_requested = Signal(str)

    def __init__(
        self,
        title: str,
        desktops: list[Desktop],
        parent: QWidget | None = None,
    ) -> None:
        flags = Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        super().__init__(parent, flags)
        self.setObjectName("movePopup")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(STYLESHEET)
        self.setMinimumWidth(268)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        heading = QLabel(t("move.title", title=title[:48]))
        heading.setObjectName("popupTitle")
        heading.setWordWrap(True)
        layout.addWidget(heading)

        list_host = QWidget()
        list_layout = QVBoxLayout(list_host)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(4)
        if not desktops:
            empty = QLabel(t("move.no_desktops"))
            empty.setObjectName("emptyHint")
            empty.setWordWrap(True)
            list_layout.addWidget(empty)
        else:
            for desktop in desktops:
                label = desktop.name or t("desktop.fallback", number=desktop.number)
                if desktop.visible:
                    label = t("move.current", label=label)
                button = QPushButton(label)
                button.setObjectName("desktopChoice")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(
                    lambda _checked=False, item=desktop: self._choose(item)
                )
                list_layout.addWidget(button)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(scroll.frameShape().NoFrame)
        scroll.setWidget(list_host)
        content_height = max(list_host.sizeHint().height(), 36)
        scroll.setFixedHeight(min(content_height, 240))
        layout.addWidget(scroll)

        create_row = QHBoxLayout()
        create_row.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(t("move.new_name"))
        self.name_edit.returnPressed.connect(self._create)
        self.name_edit.textChanged.connect(self._sync_create)
        self.create_button = QPushButton(t("move.create"))
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self._create)
        create_row.addWidget(self.name_edit, stretch=1)
        create_row.addWidget(self.create_button)
        layout.addLayout(create_row)
        self._sync_create()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#c9d4cc"))
        painter.setBrush(QColor("#f3f5f2"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)

    def _sync_create(self) -> None:
        self.create_button.setEnabled(
            parse_desktop_name(self.name_edit.text()) is not None
        )

    def _choose(self, desktop: Desktop) -> None:
        self.desktop_chosen.emit(desktop)
        self.close()

    def _create(self) -> None:
        name = parse_desktop_name(self.name_edit.text())
        if name is None:
            return
        self.create_requested.emit(name)
        self.close()


PREVIEW_SIZE = QSize(224, 126)
TILE_SIZE = QSize(248, 190)
TILE_ICON_SIZE = 48


class PreviewWorker(TaskWorker):
    """Maakt de previews één voor één, zodat de tegels zich meteen vullen."""

    preview_ready = Signal(object, object)

    def __init__(self, hwnds: list[int], parent=None) -> None:
        super().__init__(self._capture_all, parent=parent)
        self._hwnds = hwnds

    def _capture_all(self) -> None:
        for hwnd in self._hwnds:
            if self.isInterruptionRequested():
                return
            image = capture_window(hwnd, PREVIEW_SIZE * 2) or window_icon(hwnd)
            if image is not None:
                self.preview_ready.emit(hwnd, image)


def tile_pixmap(image: QImage) -> QPixmap:
    """Zet een preview gecentreerd op een vlak van vaste maat.

    Een klein beeld (het programma-icoon van een geminimaliseerd venster) wordt
    niet opgeblazen. Dubbele resolutie houdt het scherp op een 4K-scherm.
    """
    canvas = QPixmap(PREVIEW_SIZE * 2)
    canvas.fill(QColor("#eef1ee"))
    target = image.size()
    limit = PREVIEW_SIZE * 2
    if target.width() <= 64 and target.height() <= 64:
        limit = QSize(TILE_ICON_SIZE * 2, TILE_ICON_SIZE * 2)
    target.scale(limit, Qt.AspectRatioMode.KeepAspectRatio)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(
        QRect(
            (canvas.width() - target.width()) // 2,
            (canvas.height() - target.height()) // 2,
            target.width(),
            target.height(),
        ),
        image,
    )
    painter.end()
    canvas.setDevicePixelRatio(2)
    return canvas


class WindowTile(QToolButton):
    """Eén venster als aanklikbare tegel: preview, titel en huidige desktop."""

    def __init__(self, window: OpenWindow, desktop_name: str) -> None:
        super().__init__()
        self.hwnd = window.hwnd
        self._title = window.title
        self._desktop_name = desktop_name
        self.setObjectName("windowTile")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(PREVIEW_SIZE)
        self.setFixedSize(TILE_SIZE)
        self.setToolTip(window.title)
        empty = QPixmap(PREVIEW_SIZE)
        empty.fill(QColor("#eef1ee"))
        self.setIcon(QIcon(empty))
        self.toggled.connect(self._sync_text)
        self._sync_text()

    def set_preview(self, image: QImage) -> None:
        self.setIcon(QIcon(tile_pixmap(image)))

    def _sync_text(self, *_args) -> None:
        mark = "✓ " if self.isChecked() else ""
        title = self.fontMetrics().elidedText(
            mark + self._title, Qt.TextElideMode.ElideRight, PREVIEW_SIZE.width() - 8
        )
        # Een & in een titel is anders een sneltoets en verdwijnt uit beeld.
        self.setText(f"{title}\n{self._desktop_name}".replace("&", "&&"))


class StatusChip(QLabel):
    """Het statuslabel bovenaan. Met uitleg erbij is het aanklikbaar."""

    clicked = Signal()

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.detail = ""

    def set_detail(self, detail: str) -> None:
        self.detail = detail
        if detail:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(t("chip.tip"))
        else:
            self.unsetCursor()
            self.setToolTip("")

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt-naam)
        if self.detail and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            return
        super().mousePressEvent(event)


class CleanupDialog(QDialog):
    """Na het verzamelen: klik de vensters aan die dicht mogen.

    Sluiten gebeurt zoals met het kruisje. Beschermde programma's (Logi
    Options+, KeePassXC, Windows-onderdelen, PowerShell, Claude) staan er niet
    tussen.
    """

    close_requested = Signal(object)

    def __init__(
        self, windows: list[cleanup.ClosableWindow], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("shell")
        self.setWindowTitle(t("cleanup.title"))
        self.setStyleSheet(STYLESHEET)
        self.resize(1100, 700)

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        intro = QLabel(
            t("cleanup.intro")
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        sheet = QWidget()
        sheet.setObjectName("sheet")
        flow = FlowLayout(sheet, spacing=GAP_M)
        self.tiles = [WindowTile(item.window, item.app) for item in windows]
        self._pids = {item.window.hwnd: item.pid for item in windows}
        for tile in self.tiles:
            tile.toggled.connect(self._sync)
            flow.addWidget(tile)
        scroll = QScrollArea()
        scroll.setObjectName("desktopScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(sheet)
        scroll.viewport().setAutoFillBackground(False)
        root.addWidget(scroll, stretch=1)

        row = QHBoxLayout()
        row.setSpacing(GAP_S)
        row.addStretch()
        keep_button = QPushButton(t("cleanup.keep"))
        keep_button.setAutoDefault(False)
        keep_button.clicked.connect(self.reject)
        self.close_button = QPushButton()
        self.close_button.setObjectName("primary")
        # Zonder dit maakt Qt er de standaardknop van, en sluit Enter vensters.
        self.close_button.setAutoDefault(False)
        self.close_button.clicked.connect(self._close)
        row.addWidget(keep_button)
        row.addWidget(self.close_button)
        root.addLayout(row)
        self._sync()

    def set_preview(self, hwnd: object, image: object) -> None:
        for tile in self.tiles:
            if tile.hwnd == hwnd:
                tile.set_preview(image)  # type: ignore[arg-type]

    def selected_hwnds(self) -> list[int]:
        return [tile.hwnd for tile in self.tiles if tile.isChecked()]

    def _sync(self, *_args) -> None:
        count = len(self.selected_hwnds())
        self.close_button.setText(t("cleanup.close", count=count))
        self.close_button.setEnabled(count > 0)

    def _close(self) -> None:
        hwnds = self.selected_hwnds()
        if not hwnds:
            return
        self.close_requested.emit({hwnd: self._pids[hwnd] for hwnd in hwnds})
        self.accept()


class BundleDialog(QDialog):
    """Kies vensters op hun preview en zet ze samen op een nieuwe desktop."""

    bundle_requested = Signal(object, str)

    def __init__(
        self,
        windows: list[OpenWindow],
        desktop_names: dict[str, str],
        existing_names: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("shell")
        self.setWindowTitle(t("bundle.title"))
        self.setStyleSheet(STYLESHEET)
        self.resize(1100, 700)
        self._existing_names = set(existing_names)

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        root.addWidget(QLabel(t("bundle.intro")))

        sheet = QWidget()
        sheet.setObjectName("sheet")
        flow = FlowLayout(sheet, spacing=GAP_M)
        self.tiles = [
            WindowTile(window, desktop_names.get(window.desktop_guid, ""))
            for window in windows
        ]
        for tile in self.tiles:
            tile.toggled.connect(self._sync)
            flow.addWidget(tile)
        scroll = QScrollArea()
        scroll.setObjectName("desktopScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(sheet)
        scroll.viewport().setAutoFillBackground(False)
        root.addWidget(scroll, stretch=1)
        if not windows:
            root.addWidget(QLabel(t("windows.none")))

        row = QHBoxLayout()
        row.setSpacing(GAP_S)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(t("bundle.name"))
        self.name_edit.textChanged.connect(self._sync)
        cancel_button = QPushButton(t("cancel"))
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        self.bundle_button = QPushButton()
        self.bundle_button.setObjectName("primary")
        self.bundle_button.setDefault(True)
        self.bundle_button.clicked.connect(self._bundle)
        row.addWidget(self.name_edit, stretch=1)
        row.addWidget(cancel_button)
        row.addWidget(self.bundle_button)
        root.addLayout(row)
        self._sync()

    def set_preview(self, hwnd: object, image: object) -> None:
        for tile in self.tiles:
            if tile.hwnd == hwnd:
                tile.set_preview(image)  # type: ignore[arg-type]

    def selected_hwnds(self) -> list[int]:
        return [tile.hwnd for tile in self.tiles if tile.isChecked()]

    def _sync(self, *_args) -> None:
        count = len(self.selected_hwnds())
        name = parse_desktop_name(self.name_edit.text())
        if name in self._existing_names:
            text = t("bundle.to_existing", count=count)
        else:
            text = t("bundle.action", count=count)
        self.bundle_button.setText(text)
        self.bundle_button.setEnabled(count > 0 and name is not None)

    def _bundle(self) -> None:
        name = parse_desktop_name(self.name_edit.text())
        hwnds = self.selected_hwnds()
        if name is None or not hwnds:
            return
        self.bundle_requested.emit(hwnds, name)
        self.accept()


class GatherDialog(QDialog):
    """Kies het scherm voor "Alles verzamelen", en of lege desktops dicht mogen."""

    gather_requested = Signal(int, bool)

    def __init__(
        self,
        labels: list[str],
        default_index: int,
        extra_desktops: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("shell")
        self.setWindowTitle(t("gather.title"))
        self.setStyleSheet(STYLESHEET)
        self._extra_desktops = extra_desktops

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        intro = QLabel(
            t("gather.intro")
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.screen_buttons: list[QRadioButton] = []
        group = QButtonGroup(self)
        for index, label in enumerate(labels):
            button = QRadioButton(label)
            button.setChecked(index == default_index)
            group.addButton(button, index)
            self.screen_buttons.append(button)
            root.addWidget(button)

        self.close_check = QCheckBox(t("gather.close_empty"))
        self.close_check.setEnabled(extra_desktops > 0)
        if extra_desktops > 0:
            self.close_check.setToolTip(
                t("gather.close_empty_tip")
            )
        else:
            self.close_check.setToolTip(t("gather.one_desktop"))
        root.addWidget(self.close_check)

        row = QHBoxLayout()
        row.setSpacing(GAP_S)
        row.addStretch()
        cancel_button = QPushButton(t("cancel"))
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        self.gather_button = QPushButton(t("gather.action"))
        self.gather_button.setObjectName("primary")
        self.gather_button.setDefault(True)
        self.gather_button.clicked.connect(self._gather)
        row.addWidget(cancel_button)
        row.addWidget(self.gather_button)
        root.addLayout(row)

    def chosen_index(self) -> int:
        for index, button in enumerate(self.screen_buttons):
            if button.isChecked():
                return index
        return 0

    def _gather(self) -> None:
        close_empty = self.close_check.isChecked() and self._extra_desktops > 0
        if close_empty:
            answer = QMessageBox.question(
                self,
                t("gather.confirm.title"),
                (
                    t("gather.confirm.text", count=self._extra_desktops)
                ),
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.gather_requested.emit(self.chosen_index(), close_empty)
        self.accept()


# Pauze na het wisselen van desktop, voor de vensters van het terughalen opengaan.
RESTORE_SWITCH_PAUSE = 0.6
PARK_QUESTION = t("park.question")


def park_window_line(window, memory: str = "") -> str:
    """Eén venster in de parkeerlijst: wat er straks mee gebeurt."""
    mark = t("park.reopens") if window.reopen.possible else t("park.manual")
    line = f"{window.title}  ·  {mark}"
    if memory:
        # Vooraan: lange titels lopen rechts uit beeld.
        line = f"{memory}  ·  {line}"
    if looks_unsaved(window.title):
        line += f"  ·  {t('park.unsaved')}"
    return line


def window_line_with_memory(window: WindowInfo, report: MemoryReport | None) -> str:
    memory = format_window_memory(report, window.pid)
    line = format_window_line(window)
    # Vooraan: de vensterlijst is smal en lange titels lopen rechts uit beeld.
    return f"{memory} · {line}" if memory else line


def sort_by_memory(items: list, report: MemoryReport | None, pid_of) -> list:
    """Wat het meeste geheugen gebruikt eerst; zonder meting blijft de volgorde."""
    if report is None:
        return list(items)
    return sorted(items, key=lambda item: -report.per_pid.get(pid_of(item), 0))


def format_parked_item(parked: ParkedDesktop) -> str:
    """Twee regels in de lijst van geparkeerde desktops."""
    note = parked.note or t("parked.no_note")
    count = len(parked.windows)
    reopen = len(parked.reopenable)
    details = (
        t(
            "parked.details",
            name=parked.desktop_name,
            moment=parked.parked_at,
            count=count,
            reopen=reopen,
        )
    )
    if parked.restored_at:
        details += " · " + t("parked.restored", moment=parked.restored_at[-1])
    return f"{note}\n{details}"


class ParkDialog(QDialog):
    """Bevestigen: deze vensters gaan dicht, met één zin als geheugensteun."""

    park_requested = Signal(str)

    def __init__(
        self,
        desktop_label: str,
        candidates: list[ParkCandidate],
        parent: QWidget | None = None,
        memory: MemoryReport | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("shell")
        self.setWindowTitle(t("park.title", desktop=desktop_label))
        self.setStyleSheet(STYLESHEET)
        self.resize(760, 560)
        self._count = len(candidates)

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        question = QLabel(PARK_QUESTION)
        question.setObjectName("parkQuestion")
        root.addWidget(question)
        self.note_edit = QLineEdit()
        self.note_edit.setPlaceholderText(t("park.example"))
        self.note_edit.textChanged.connect(self._sync)
        root.addWidget(self.note_edit)

        if candidates:
            intro = QLabel(t("park.closing", count=self._count))
        else:
            intro = QLabel(t("park.no_windows"))
        intro.setWordWrap(True)
        root.addWidget(intro)
        self.window_list = QListWidget()
        for candidate in sort_by_memory(candidates, memory, lambda c: c.pid):
            item = QListWidgetItem(
                park_window_line(
                    candidate.window, format_window_memory(memory, candidate.pid)
                )
            )
            item.setToolTip(candidate.window.reopen.label or candidate.window.reopen.reason)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.window_list.addItem(item)
        root.addWidget(self.window_list, stretch=1)
        hint = QLabel(
            t("park.hint")
        )
        hint.setObjectName("summary")
        hint.setWordWrap(True)
        root.addWidget(hint)

        row = QHBoxLayout()
        row.addStretch()
        cancel_button = QPushButton(t("cancel"))
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        self.park_button = QPushButton(t("park.confirm", count=self._count))
        self.park_button.setObjectName("primary")
        # Geen standaardknop: Enter in het tekstveld mag geen vensters sluiten.
        self.park_button.setAutoDefault(False)
        self.park_button.setDefault(False)
        self.park_button.clicked.connect(self._park)
        row.addWidget(cancel_button)
        row.addWidget(self.park_button)
        root.addLayout(row)
        self._sync()

    def _sync(self, *_args) -> None:
        self.park_button.setEnabled(bool(self.note_edit.text().strip()) and self._count > 0)

    def _park(self) -> None:
        note = self.note_edit.text().strip()
        if not note or not self._count:
            return
        self.park_requested.emit(note)
        self.accept()


def idle_text(candidate: Candidate, now: datetime) -> str:
    """'3 u niet vooraan', of 'meer dan 2 u' als het nooit gezien is."""
    if candidate.last_seen is None:
        return t("question.idle_long")
    hours = int((now - candidate.last_seen).total_seconds() // 3600)
    return t("question.idle", hours=max(hours, 2))


def candidate_line(candidate: Candidate, now: datetime) -> str:
    label = candidate.label
    if candidate.kind == "desktop":
        label = t("question.desktop_label", name=label)
    return (
        f"{label}  ·  {format_bytes(candidate.bytes)}"
        f"  ·  {idle_text(candidate, now)}"
    )


def choice_text(choice: str) -> str:
    """Het antwoord zoals je het ziet; in het log staat de vaste waarde."""
    if choice == opruimen.PARK:
        return t("question.choice.park")
    if choice == opruimen.CLOSE:
        return t("question.choice.close")
    return t("question.choice.keep")


class MemoryQuestion(QWidget):
    """Klein venster rechtsonder: mag dit dicht? Doet zelf niets zonder klik.

    Het pakt de focus niet af: je typt gewoon verder in wat je deed. Elke
    regel krijgt één knop voor de actie en één om het te laten staan. Bij een
    app is er ook "Toon app": eerst kijken, de vraag blijft open.
    """

    answered = Signal(object, str)
    show_requested = Signal(object)
    dismissed = Signal(list)

    def __init__(self, survey: Survey, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("shell")
        self.setWindowTitle(t("question.title"))
        self.setStyleSheet(STYLESHEET)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._survey = survey
        self._open: list[Candidate] = list(survey.candidates)
        self._rows: dict[int, tuple[QLabel, list[QPushButton]]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_L, GAP_M, GAP_L, GAP_M)
        root.setSpacing(GAP_S)
        heading = QLabel(t("question.heading", percent=survey.percent))
        heading.setObjectName("parkQuestion")
        root.addWidget(heading)
        detail = QLabel(
            t("question.detail", used=format_bytes(survey.used), limit=format_bytes(survey.limit))
        )
        detail.setObjectName("summary")
        root.addWidget(detail)
        if survey.claude_line:
            self.claude_label = QLabel(survey.claude_line)
            self.claude_label.setWordWrap(True)
            root.addWidget(self.claude_label)
        for index, candidate in enumerate(survey.candidates):
            root.addLayout(self._row(index, candidate))
        bottom = QHBoxLayout()
        bottom.addStretch()
        self.keep_all_button = QPushButton(t("question.keep_all"))
        self.keep_all_button.setAutoDefault(False)
        self.keep_all_button.clicked.connect(self._keep_all)
        bottom.addWidget(self.keep_all_button)
        root.addLayout(bottom)
        self.setMinimumWidth(460)

    def _row(self, index: int, candidate: Candidate) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(4)
        text = QLabel(candidate_line(candidate, self._survey.moment))
        text.setWordWrap(True)
        box.addWidget(text)
        buttons = QHBoxLayout()
        action = QPushButton(t("park.action") if candidate.kind == "desktop" else t("question.close"))
        action.setObjectName("primary")
        action.setAutoDefault(False)
        action.clicked.connect(lambda _=False, i=index: self._answer(i, candidate.action))
        keep = QPushButton(t("question.keep"))
        keep.setAutoDefault(False)
        keep.clicked.connect(lambda _=False, i=index: self._answer(i, opruimen.KEEP))
        buttons.addWidget(action)
        buttons.addWidget(keep)
        row = [action, keep]
        if candidate.hwnds:
            show = QPushButton(t("question.show"))
            show.setAutoDefault(False)
            show.clicked.connect(lambda _=False, c=candidate: self.show_requested.emit(c))
            buttons.addWidget(show)
            row.append(show)
        buttons.addStretch()
        box.addLayout(buttons)
        self._rows[index] = (text, row)
        return box

    def buttons_for(self, index: int) -> list[QPushButton]:
        return self._rows[index][1]

    @property
    def unanswered(self) -> list[Candidate]:
        return list(self._open)

    def mark_not_shown(self, candidate: Candidate) -> None:
        """Zeg het bij de regel zelf; het log leest niemand op dat moment."""
        text, _buttons = self._rows[self._survey.candidates.index(candidate)]
        line = candidate_line(candidate, self._survey.moment)
        text.setText(f"{line}  ·  {t('question.not_shown')}")

    def _answer(self, index: int, choice: str) -> None:
        candidate = self._survey.candidates[index]
        if candidate not in self._open:
            return
        self._open.remove(candidate)
        text, buttons = self._rows[index]
        for button in buttons:
            button.setEnabled(False)
        text.setText(f"{text.text()}  ·  {choice_text(choice)}")
        self.answered.emit(candidate, choice)
        if not self._open:
            self.close()

    def _keep_all(self) -> None:
        for index, candidate in enumerate(self._survey.candidates):
            if candidate in self._open:
                self._answer(index, opruimen.KEEP)
        self.close()

    def place_bottom_right(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.adjustSize()
        self.move(
            area.right() - self.width() - GAP_XL,
            area.bottom() - self.height() - GAP_XL,
        )

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt API
        left, self._open = list(self._open), []
        self.dismissed.emit(left)
        super().closeEvent(event)


class ParkedListDialog(QDialog):
    """Kies een geparkeerde desktop om terug te halen."""

    restore_requested = Signal(object)

    def __init__(
        self, parked: list[ParkedDesktop], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("shell")
        self.setWindowTitle(t("parked.title"))
        self.setStyleSheet(STYLESHEET)
        self.resize(760, 520)
        self._parked = list(parked)

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        root.addWidget(
            QLabel(t("parked.choose") if parked else t("parked.none"))
        )
        self.parked_list = QListWidget()
        for index, item in enumerate(self._parked):
            entry = QListWidgetItem(format_parked_item(item))
            entry.setData(Qt.ItemDataRole.UserRole, index)
            self.parked_list.addItem(entry)
        if self._parked:
            self.parked_list.setCurrentRow(0)
        self.parked_list.itemSelectionChanged.connect(self._sync)
        self.parked_list.itemDoubleClicked.connect(lambda _item: self._restore())
        root.addWidget(self.parked_list, stretch=1)

        row = QHBoxLayout()
        row.addStretch()
        cancel_button = QPushButton(t("cancel"))
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        self.restore_button = QPushButton(t("parked.restore"))
        self.restore_button.setObjectName("primary")
        self.restore_button.setDefault(True)
        self.restore_button.clicked.connect(self._restore)
        row.addWidget(cancel_button)
        row.addWidget(self.restore_button)
        root.addLayout(row)
        self._sync()

    def selected(self) -> ParkedDesktop | None:
        item = self.parked_list.currentItem()
        if item is None:
            return None
        return self._parked[int(item.data(Qt.ItemDataRole.UserRole))]

    def _sync(self) -> None:
        self.restore_button.setEnabled(self.selected() is not None)

    def _restore(self) -> None:
        parked = self.selected()
        if parked is None:
            return
        self.restore_requested.emit(parked)
        self.accept()


class RestoreDialog(QDialog):
    """Na het terughalen: de zin groot bovenaan, en wat je zelf moet openen.

    Zonder ouder, zodat het venster op de teruggehaalde desktop verschijnt en
    niet op die van het hoofdvenster.
    """

    def __init__(self, result: RestoreResult) -> None:
        super().__init__(None)
        parked = result.parked
        self.setObjectName("shell")
        self.setWindowTitle(t("restore.title", name=parked.desktop_name))
        self.setStyleSheet(STYLESHEET)
        self.resize(720, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)
        note = QLabel(parked.note or t("restore.no_note"))
        note.setObjectName("parkNote")
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(note)
        root.addWidget(
            QLabel(
                t("restore.details", moment=parked.parked_at, count=len(result.opened))
            )
        )
        manual = parked.manual
        if manual or result.failed:
            kicker = QLabel(t("restore.manual"))
            kicker.setObjectName("kicker")
            root.addWidget(kicker)
            self.manual_list = QListWidget()
            for window in manual:
                item = QListWidgetItem(window.title)
                item.setToolTip(window.reopen.reason or window.exe_path)
                self.manual_list.addItem(item)
            for line in result.failed:
                self.manual_list.addItem(QListWidgetItem(t("restore.failed", line=line)))
            root.addWidget(self.manual_list, stretch=1)
        else:
            self.manual_list = None
            root.addWidget(QLabel(t("restore.nothing_manual")))
            root.addStretch()

        row = QHBoxLayout()
        row.addStretch()
        done = QPushButton(t("restore.done"))
        done.setObjectName("primary")
        done.setDefault(True)
        done.clicked.connect(self.accept)
        row.addWidget(done)
        root.addLayout(row)


class DesktopSwitcherBar(QWidget):
    desktop_chosen = Signal(object)
    closed_by_user = Signal()
    moved_by_user = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        # Bewust geen Qt.Tool: die stijl geeft WS_EX_TOOLWINDOW, en dan kent
        # Windows het venster geen ApplicationView toe, waardoor vastpinnen op
        # alle desktops faalt met TYPE_E_ELEMENTNOTFOUND. Een gewoon venster
        # met een eigenaar (parent) blijft even goed uit de taakbalk en uit
        # Alt+Tab, maar is voor de shell wel een volwaardig venster.
        flags = (
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        super().__init__(parent, flags)
        self.setObjectName("switcherBar")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle(t("switcher.title"))
        self.setStyleSheet(STYLESHEET)
        self._drag_offset: QPoint | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(10, 8, 8, 8)
        root.setSpacing(8)

        self._chips_host = QWidget()
        self._chips_host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._flow = FlowLayout(self._chips_host, spacing=6)
        root.addWidget(self._chips_host, stretch=1)

        self.close_button = QPushButton("×")
        self.close_button.setObjectName("switcherClose")
        self.close_button.setToolTip(t("switcher.hide"))
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setFixedSize(22, 22)
        self.close_button.clicked.connect(lambda _checked=False: self._hide_from_user())
        root.addWidget(self.close_button, alignment=Qt.AlignmentFlag.AlignTop)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#c9d4cc"))
        painter.setBrush(QColor("#f3f5f2"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)

    def set_desktops(self, desktops: list[Desktop]) -> None:
        while self._flow.count():
            item = self._flow.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for desktop in desktops:
            label = desktop.name or t("desktop.fallback", number=desktop.number)
            chip = QPushButton(label)
            chip.setObjectName(
                "switcherChipCurrent" if desktop.visible else "switcherChip"
            )
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.setToolTip(t("desktop.switch_to", name=label))
            chip.clicked.connect(bind_desktop(self._choose, desktop))
            self._flow.addWidget(chip)
        self.adjustSize()

    def _choose(self, desktop: Desktop) -> None:
        self.desktop_chosen.emit(desktop)

    def _hide_from_user(self) -> None:
        was_visible = self.isVisible()
        self.hide()
        if was_visible:
            self.closed_by_user.emit()

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self._hide_from_user()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None:
            self._drag_offset = None
            self.moved_by_user.emit(self.x(), self.y())
        super().mouseReleaseEvent(event)


class DesktopWindow(QWidget):
    def __init__(
        self,
        manager: DesktopManager | None = None,
        config_path: Path | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("shell")
        self.setWindowTitle(t("app.name"))
        self.setMinimumSize(QSize(900, 640))
        self.setStyleSheet(STYLESHEET)

        # Eén blijvend PowerShell-proces: elke actie kostte anders ~1,1 s aan
        # opstarten en module laden. Het start pas bij de eerste actie.
        self._manager = manager or DesktopManager(PersistentPowerShellRunner())
        self._config_path = config_path
        self._worker: TaskWorker | None = None
        self._pending_on_ok = None
        self._busy = False
        self._desktops: list[Desktop] = []
        self._windows: list[WindowInfo] = []
        self._selected_number: int | None = None
        self._tray: QSystemTrayIcon | None = None
        self._caption_hook: RestoreButtonHook | None = None
        self._move_popup: MoveToDesktopPopup | None = None
        self._bundle_dialog: BundleDialog | None = None
        self._gather_dialog: GatherDialog | None = None
        self._cleanup_dialog: CleanupDialog | None = None
        self._preview_worker: PreviewWorker | None = None
        self._switcher: DesktopSwitcherBar | None = None
        self._switcher_pin_worker: TaskWorker | None = None
        self._switcher_poll_worker: TaskWorker | None = None
        self._switcher_timer: QTimer | None = None
        self._switcher_pinned_hwnd: int | None = None
        self._switcher_unpinnable: set[int] = set()
        self._switcher_placed = False
        self._activity_timer: QTimer | None = None
        self._activity_tracker: Tracker | None = None
        self._park_dialog: ParkDialog | None = None
        self._parked_dialog: ParkedListDialog | None = None
        self._restore_dialogs: list[RestoreDialog] = []
        self._memory_worker: TaskWorker | None = None
        # De vraag "mag dit dicht?": meting op de achtergrond, het venster,
        # en de CPU-tijden van de vorige tik om "bijna geen CPU" te meten.
        self._memory_question_worker: TaskWorker | None = None
        self._memory_question: MemoryQuestion | None = None
        self._memory_question_last: datetime | None = None
        self._cpu_snapshot: tuple[float, dict[int, int]] | None = None
        # GUID per desktopnummer en het gemeten geheugen, uit de laatste meting.
        self._memory_guids: list[str] = []
        self._memory = None

        root = QVBoxLayout(self)
        root.setContentsMargins(GAP_XL, GAP_L, GAP_XL, GAP_L)
        root.setSpacing(GAP_M)

        header = QHBoxLayout()
        header.setSpacing(GAP_S)
        title = QLabel(t("app.name"))
        title.setObjectName("title")
        self.status_chip = StatusChip(t("chip.not_loaded"))
        self.status_chip.clicked.connect(self._show_chip_detail)
        self.status_chip.setObjectName("statusChip")
        self.summary_label = QLabel(t("main.nothing_done"))
        self.summary_label.setObjectName("summary")
        self.summary_label.setWordWrap(True)
        self.refresh_button = QPushButton(t("main.refresh"))
        self.refresh_button.clicked.connect(self.refresh)
        self.tray_button = QPushButton(t("main.to_tray"))
        self.tray_button.clicked.connect(self._hide_to_tray)
        self.switcher_button = QPushButton(t("switcher.hide"))
        self.switcher_button.clicked.connect(self._toggle_switcher)
        header.addWidget(title)
        header.addSpacing(GAP_S)
        header.addWidget(self.status_chip)
        header.addSpacing(GAP_S)
        header.addWidget(self.summary_label, stretch=1)
        header.addWidget(self.refresh_button)
        header.addWidget(self.switcher_button)
        header.addWidget(self.tray_button)
        root.addLayout(header)
        root.addSpacing(GAP_S)

        self.new_button = QPushButton(t("main.new"))
        self.new_button.setObjectName("compact")
        self.new_button.clicked.connect(self._on_new_clicked)
        self.parked_button = QPushButton(t("main.parked"))
        self.parked_button.setObjectName("compact")
        self.parked_button.setToolTip(t("main.parked_tip"))
        self.parked_button.clicked.connect(self._on_parked_clicked)
        desktop_actions = QWidget()
        desktop_actions_layout = QHBoxLayout(desktop_actions)
        desktop_actions_layout.setContentsMargins(0, 0, 0, 0)
        desktop_actions_layout.setSpacing(GAP_S)
        self.gather_button = QPushButton(t("main.gather"))
        self.gather_button.setObjectName("compact")
        self.gather_button.setToolTip(
            t("main.gather_tip")
        )
        self.gather_button.clicked.connect(self._on_gather_clicked)
        desktop_actions_layout.addWidget(self.gather_button)
        desktop_actions_layout.addWidget(self.parked_button)
        desktop_actions_layout.addWidget(self.new_button)
        desktops_block, desktops_layout = _card(t("main.desktops"), desktop_actions)

        sheet = QWidget()
        sheet.setObjectName("sheet")
        sheet_layout = QVBoxLayout(sheet)
        sheet_layout.setContentsMargins(0, 0, 0, 0)
        self.empty_desktops = QLabel(
            t("main.no_desktops")
        )
        self.empty_desktops.setObjectName("emptyHint")
        self.empty_desktops.setWordWrap(True)
        sheet_layout.addWidget(self.empty_desktops)
        self.desktop_rows = QVBoxLayout()
        self.desktop_rows.setSpacing(GAP_S)
        sheet_layout.addLayout(self.desktop_rows)
        sheet_layout.addStretch()
        desktops_scroll = QScrollArea()
        desktops_scroll.setObjectName("desktopScroll")
        desktops_scroll.setWidgetResizable(True)
        desktops_scroll.setFrameShape(desktops_scroll.frameShape().NoFrame)
        desktops_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        desktops_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        desktops_scroll.setWidget(sheet)
        # Anders vult het scrollvlak zich met de grijze vensterkleur, binnen
        # een witte kaart.
        desktops_scroll.viewport().setAutoFillBackground(False)
        desktops_layout.addWidget(desktops_scroll, stretch=1)
        self.shared_memory_label = QLabel("")
        self.shared_memory_label.setObjectName("sharedMemory")
        self.shared_memory_label.setWordWrap(True)
        self.shared_memory_label.setToolTip(
            t("main.shared_tip")
        )
        self.shared_memory_label.hide()
        desktops_layout.addWidget(self.shared_memory_label)

        self.bundle_button = QPushButton(t("main.bundle"))
        self.bundle_button.setObjectName("compact")
        self.bundle_button.setToolTip(
            t("main.bundle_tip")
        )
        self.bundle_button.clicked.connect(self._on_bundle_clicked)
        windows_block, windows_layout = _card(t("main.windows"), self.bundle_button)
        self.window_list = QListWidget()
        self.window_list.setObjectName("windowList")
        self.window_list.itemSelectionChanged.connect(self._sync_window_actions)
        windows_layout.addWidget(self.window_list, stretch=1)
        window_actions = QHBoxLayout()
        window_actions.setSpacing(GAP_S)
        self.move_button = QPushButton(t("main.move"))
        self.move_button.clicked.connect(self._on_move_clicked)
        self.pin_button = QPushButton(t("main.pin"))
        self.pin_button.clicked.connect(self._on_pin_clicked)
        self.unpin_button = QPushButton(t("main.unpin"))
        self.unpin_button.clicked.connect(self._on_unpin_clicked)
        window_actions.addWidget(self.move_button)
        window_actions.addWidget(self.pin_button)
        window_actions.addWidget(self.unpin_button)
        window_actions.addStretch()
        windows_layout.addLayout(window_actions)

        columns = QSplitter(Qt.Orientation.Horizontal)
        # De greep is onzichtbaar en dient als goot tussen de twee kaarten.
        columns.setHandleWidth(GAP_L)
        columns.addWidget(desktops_block)
        columns.addWidget(windows_block)
        # De desktoprijen hebben drie knoppen naast elkaar en hebben de breedte
        # nodig; vensterregels passen in minder.
        columns.setStretchFactor(0, 3)
        columns.setStretchFactor(1, 2)
        columns.setChildrenCollapsible(False)
        columns.setSizes([540, 320])
        desktops_block.setMinimumHeight(240)
        windows_block.setMinimumHeight(240)
        root.addWidget(columns, stretch=1)

        self.layout_list = QListWidget(self)
        self.layout_list.hide()
        for name in load_layout_names(self._config_path):
            self.layout_list.addItem(name)
        layout_card, layout_layout = _card(t("layout.title"))
        layout_layout.setSpacing(GAP_S)
        self.layout_chips = LayoutChipStrip()
        self.layout_chips.name_selected.connect(self.layout_list.setCurrentRow)
        self._sync_layout_chips()
        layout_layout.addWidget(self.layout_chips)
        name_row = QHBoxLayout()
        name_row.setSpacing(GAP_S)
        self.layout_edit = QLineEdit()
        self.layout_edit.setPlaceholderText(t("layout.new_name"))
        self.layout_edit.returnPressed.connect(self._add_layout_name)
        add_button = QPushButton(t("layout.add"))
        add_button.clicked.connect(self._add_layout_name)
        remove_name_button = QPushButton(t("layout.remove"))
        remove_name_button.clicked.connect(self._remove_layout_name)
        self.ensure_button = QPushButton(t("layout.apply"))
        self.ensure_button.setObjectName("primary")
        self.ensure_button.clicked.connect(self._on_ensure_clicked)
        name_row.addWidget(self.layout_edit, stretch=1)
        name_row.addWidget(add_button)
        name_row.addWidget(remove_name_button)
        # De hoofdactie apart van het beheer van de namen.
        name_row.addSpacing(GAP_L)
        name_row.addWidget(self.ensure_button)
        layout_layout.addLayout(name_row)
        root.addWidget(layout_card)

        log_card, log_layout = _card(t("main.log"))
        log_layout.setSpacing(GAP_S)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText(t("main.log_empty"))
        self.log.setMaximumHeight(62)
        self.log.setMinimumHeight(40)
        self.log.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        log_layout.addWidget(self.log)
        root.addWidget(log_card)

        self._append_log(t("log.started", version=version_label()))
        self._setup_tray()
        self._setup_switcher()
        self._sync_window_actions()
        self._start_caption_hook()
        self._start_activity_tracking()

    def refresh(self) -> None:
        self._run_task(self._snapshot, self._apply_snapshot)

    def _layout_names(self) -> list[str]:
        return [
            self.layout_list.item(index).text()
            for index in range(self.layout_list.count())
        ]

    def _sync_layout_chips(self) -> None:
        self.layout_chips.set_names(
            self._layout_names(),
            selected=self.layout_list.currentRow(),
        )

    def _add_layout_name(self) -> None:
        name = self.layout_edit.text().strip()
        if not name or name in self._layout_names():
            return
        self.layout_list.addItem(name)
        self.layout_edit.clear()
        save_layout_names(self._layout_names(), self._config_path)
        self._sync_layout_chips()

    def _remove_layout_name(self) -> None:
        row = self.layout_list.currentRow()
        if row < 0:
            return
        self.layout_list.takeItem(row)
        save_layout_names(self._layout_names(), self._config_path)
        self._sync_layout_chips()

    def _selected_desktop(self) -> Desktop | None:
        for desktop in self._desktops:
            if desktop.number == self._selected_number:
                return desktop
        return next((item for item in self._desktops if item.visible), None)

    def _selected_window(self) -> WindowInfo | None:
        item = self.window_list.currentItem()
        if item is None:
            return None
        hwnd = item.data(Qt.ItemDataRole.UserRole)
        for window in self._windows:
            if window.hwnd == hwnd:
                return window
        return None

    def _snapshot(self) -> tuple[list[Desktop], list[WindowInfo]]:
        return (
            self._manager.list_desktops(),
            self._manager.list_windows(exclude_pid=os.getpid()),
        )

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        enabled = not busy
        self.ensure_button.setEnabled(enabled)
        self.new_button.setEnabled(enabled)
        self.parked_button.setEnabled(enabled)
        self.gather_button.setEnabled(enabled)
        self.bundle_button.setEnabled(enabled)
        self.refresh_button.setEnabled(enabled)
        self._sync_window_actions()

    def _set_chip(self, text: str, *, warn: bool = False, detail: str = "") -> None:
        self.status_chip.setText(text)
        self.status_chip.set_detail(detail)
        self.status_chip.setObjectName("statusChipWarn" if warn else "statusChip")
        self.status_chip.style().unpolish(self.status_chip)
        self.status_chip.style().polish(self.status_chip)

    def _show_chip_detail(self) -> None:
        detail = self.status_chip.detail
        if detail:
            QMessageBox.information(self, self.status_chip.text(), detail)

    def _user_task_in_flight(self) -> bool:
        """Alleen een lopende gebruikersactie mag een volgende tegenhouden."""
        return self._busy or self._worker is not None

    def _task_in_flight(self) -> bool:
        """Ook achtergrondwerk telt mee, zodat polls en pins niet opstapelen."""
        if self._user_task_in_flight():
            return True
        return (
            self._switcher_poll_worker is not None
            or self._switcher_pin_worker is not None
        )

    def _detach_worker(self, worker: TaskWorker) -> None:
        """Knoop de resultaatsignalen los; finished blijft hangen voor het opruimen.

        Per signaal, niet via worker.disconnect(): die vorm zonder argumenten
        bestaat niet in PySide6 en wierp een TypeError die hier werd opgevangen.
        Er werd dus in de praktijk nooit iets losgeknoopt.
        """
        for signal in (worker.finished_ok, worker.failed):
            try:
                signal.disconnect()
            except (RuntimeError, TypeError):
                pass

    def _run_task(self, fn, on_ok, busy_text: str = t("main.busy")) -> None:
        if self._user_task_in_flight():
            self._append_log(t("log.still_busy"))
            return
        self._set_busy(True)
        self.summary_label.setText(busy_text)
        self._set_chip(t("chip.busy"))
        self._pending_on_ok = on_ok
        worker = TaskWorker(fn, parent=self)
        worker.finished_ok.connect(self._on_task_ok)
        worker.failed.connect(self._on_task_failed)
        self._worker = worker
        worker.start()

    def _on_task_ok(self, result: object) -> None:
        worker = self._worker
        on_ok = self._pending_on_ok
        self._pending_on_ok = None
        if worker is not None:
            self._detach_worker(worker)
        try:
            if on_ok is not None:
                on_ok(result)
        finally:
            self._worker = None
            self._set_busy(False)
            self._pin_switcher()

    def _on_task_failed(self, message: str) -> None:
        worker = self._worker
        self._pending_on_ok = None
        if worker is not None:
            self._detach_worker(worker)
        try:
            self._on_failed(message)
        finally:
            self._worker = None
            self._set_busy(False)

    def _apply_snapshot(self, snapshot: object) -> None:
        desktops, windows = snapshot  # type: ignore[misc]
        self._desktops = list(desktops)
        self._windows = list(windows)
        current = next((item for item in self._desktops if item.visible), None)
        numbers = {item.number for item in self._desktops}
        if self._selected_number not in numbers:
            self._selected_number = current.number if current else None
        if not self._desktops:
            self._set_chip(t("chip.no_desktop"), warn=True)
            self._append_log(
                t("log.no_desktops")
            )
        elif current:
            self._set_chip(current.name or t("desktop.fallback", number=current.number))
        else:
            self._set_chip(t("chip.no_desktop"), warn=True)
        self.summary_label.setText(
            t("main.counts", desktops=len(self._desktops), windows=len(self._windows))
        )
        self._render_desktops()
        self._render_windows()
        self._rebuild_tray_menu()
        self._sync_window_actions()
        self._sync_switcher()
        self._start_memory_measure()

    def _render_desktops(self) -> None:
        while self.desktop_rows.count():
            item = self.desktop_rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not self._desktops:
            self.empty_desktops.show()
            return
        self.empty_desktops.hide()
        for desktop in self._desktops:
            row = DesktopRow(
                desktop,
                selected=desktop.number == self._selected_number,
                on_select=bind_desktop(self._select_desktop, desktop),
                on_switch=bind_desktop(self._switch_desktop, desktop),
                on_rename=bind_desktop(self._rename_desktop, desktop),
                on_remove=bind_desktop(self._remove_desktop, desktop),
                on_park=bind_desktop(self._on_park_clicked, desktop),
                memory_text=self._memory_text(desktop),
            )
            self.desktop_rows.addWidget(row)

    def _render_windows(self) -> None:
        selected = self._selected_window()
        self.window_list.clear()
        for window in sort_by_memory(self._windows, self._memory, lambda w: w.pid):
            item = QListWidgetItem(window_line_with_memory(window, self._memory))
            item.setData(Qt.ItemDataRole.UserRole, window.hwnd)
            self.window_list.addItem(item)
            if selected is not None and window.hwnd == selected.hwnd:
                self.window_list.setCurrentItem(item)
        if not self._windows:
            placeholder = QListWidgetItem(t("windows.none"))
            placeholder.setFlags(Qt.ItemFlag.NoItemFlags)
            self.window_list.addItem(placeholder)

    def _select_desktop(self, desktop: Desktop) -> None:
        self._selected_number = desktop.number
        self._render_desktops()
        self._sync_window_actions()

    def _sync_window_actions(self) -> None:
        desktop = self._selected_desktop()
        window = self._selected_window()
        ready = (not self._busy) and desktop is not None and window is not None
        self.move_button.setEnabled(ready)
        has_window = (not self._busy) and window is not None
        self.pin_button.setEnabled(has_window)
        self.unpin_button.setEnabled(has_window)
        if desktop is not None:
            label = desktop.name or t("desktop.fallback_lower", number=desktop.number)
            self.move_button.setText(t("main.move_to", name=label))
        else:
            self.move_button.setText(t("main.move"))

    def _on_ensure_clicked(self) -> None:
        names = self._layout_names()
        save_layout_names(names, self._config_path)

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.ensure_layout(names)
            return self._snapshot()

        self._append_log(t("log.layout_start"))
        self._run_task(work, self._after_ensure)

    def _after_ensure(self, snapshot: object) -> None:
        self._append_log(t("log.layout_done"))
        self._apply_snapshot(snapshot)

    def _on_new_clicked(self) -> None:
        name, accepted = QInputDialog.getText(self, t("new.title"), t("new.name"))
        name = name.strip()
        if not accepted or not name:
            return
        if any(desktop.name == name for desktop in self._desktops):
            self._append_log(t("new.exists", name=name))
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.create_named(name)
            return self._snapshot()

        self._append_log(t("log.create", name=name))
        self._run_task(work, self._apply_snapshot)

    def _switch_desktop(self, desktop: Desktop) -> None:
        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.switch_desktop(desktop)
            return self._snapshot()

        self._append_log(t("desktop.switch_to", name=desktop.name or desktop.number))
        self._run_task(work, self._apply_snapshot)

    def _rename_desktop(self, desktop: Desktop) -> None:
        name, accepted = QInputDialog.getText(
            self, t("rename.title"), t("rename.name"), text=desktop.name
        )
        name = name.strip()
        if not accepted or not name or name == desktop.name:
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.rename_desktop(desktop, name)
            return self._snapshot()

        self._append_log(t("log.rename", old=desktop.name, new=name))
        self._run_task(work, self._apply_snapshot)

    def _remove_desktop(self, desktop: Desktop) -> None:
        from activity_capture import desktop_names, desktop_order

        # Voor de vraag vastleggen welke desktop bedoeld is: nummers verschuiven.
        order = desktop_order()
        known = desktops_from_registry(order, desktop_names(), None)
        match = next((item for item in known if item.number == desktop.number), None)
        if match is None or match.name != desktop.name:
            self._append_log(
                t("remove.changed", name=desktop.name or desktop.number)
            )
            self.refresh()
            return
        guid = order[desktop.number]
        answer = QMessageBox.question(
            self,
            t("remove.title"),
            (
                t("remove.question", name=desktop.name or desktop.number)
            ),
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            if self._manager.remove_desktops([guid], spare_current=False):
                raise VirtualDesktopError(
                    t("remove.failed", name=desktop.name or desktop.number)
                )
            return self._snapshot()

        self._append_log(t("log.remove", name=desktop.name or desktop.number))
        self._run_task(work, self._apply_snapshot)

    def _on_move_clicked(self) -> None:
        desktop = self._selected_desktop()
        window = self._selected_window()
        if desktop is None or window is None:
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.move_window(window.hwnd, desktop)
            return self._snapshot()

        self._append_log(f"{window.title} → {desktop.name or desktop.number}")
        self._run_task(work, self._apply_snapshot)

    def _on_bundle_clicked(self) -> None:
        def work() -> tuple[list[OpenWindow], dict[str, str], list[Desktop]]:
            from activity_capture import current_desktop_guid, desktop_order

            order = desktop_order()
            desktops = self._manager.poll_desktops()
            names = {
                guid.upper(): desktop.name for guid, desktop in zip(order, desktops)
            }
            windows = list_open_windows(exclude_pid=os.getpid())
            return (
                sort_by_desktop(windows, order, current_desktop_guid()),
                names,
                desktops,
            )

        self._run_task(work, self._open_bundle_dialog)

    def _open_bundle_dialog(self, result: object) -> None:
        windows, names, desktops = result  # type: ignore[misc]
        self.summary_label.setText(t("bundle.counts", count=len(windows)))
        current = next((item for item in desktops if item.visible), None)
        self._set_chip(current.name if current else t("chip.no_desktop"), warn=not current)
        dialog = BundleDialog(
            windows, names, [item.name for item in desktops], parent=self
        )
        dialog.bundle_requested.connect(self._bundle_windows)
        dialog.finished.connect(self._on_bundle_dialog_closed)
        worker = PreviewWorker([window.hwnd for window in windows], parent=self)
        worker.preview_ready.connect(dialog.set_preview)
        worker.failed.connect(self._on_preview_failed)
        self._bundle_dialog = dialog
        self._preview_worker = worker
        # open() en niet exec(): die laatste zou deze taak laten openstaan zolang
        # het keuzescherm er is.
        dialog.open()
        worker.start()

    def _on_preview_failed(self, message: str) -> None:
        self._append_log(t("log.previews_failed", message=message))

    def _stop_previews(self) -> None:
        worker, self._preview_worker = self._preview_worker, None
        if worker is None:
            return
        try:
            worker.requestInterruption()
            worker.preview_ready.disconnect()
        except (RuntimeError, TypeError):
            # Al klaar en opgeruimd via finished.
            pass

    def _on_bundle_dialog_closed(self, _result: int = 0) -> None:
        self._stop_previews()
        dialog, self._bundle_dialog = self._bundle_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _bundle_windows(self, hwnds: object, name: str) -> None:
        handles = list(hwnds)  # type: ignore[call-overload]
        titles = {hwnd: window_title(hwnd) or str(hwnd) for hwnd in handles}

        def work() -> tuple[list[int], tuple[list[Desktop], list[WindowInfo]]]:
            return self._manager.bundle_windows(handles, name), self._snapshot()

        def done(result: object) -> None:
            failed, snapshot = result  # type: ignore[misc]
            self._apply_snapshot(snapshot)
            moved = len(handles) - len(failed)
            self._append_log(t("bundle.log.done", moved=moved, total=len(handles), name=name))
            for hwnd in failed:
                self._append_log(t("bundle.log.failed", title=titles.get(hwnd, hwnd)))
            if failed:
                self._set_chip(t("chip.not_all_moved"), warn=True)

        self._append_log(t("bundle.log.start", name=name, count=len(handles)))
        self._run_task(work, done)

    def _on_gather_clicked(self) -> None:
        if self._user_task_in_flight() or self._gather_dialog is not None:
            return
        monitors = screens.list_monitors()
        if not monitors:
            self._append_log(t("gather.log.no_screen"))
            return
        here = screens.monitor_of_window(int(self.winId()))
        default = screens.default_monitor_index(monitors, here)
        labels = [
            screens.describe_monitor(
                number, monitor, here=screens.same_monitor(monitor, here)
            )
            for number, monitor in enumerate(monitors, start=1)
        ]
        extra = max(0, len(self._desktops) - 1)
        dialog = GatherDialog(labels, default, extra, parent=self)
        dialog.gather_requested.connect(
            lambda index, close_empty: self._gather_all(
                monitors[index], labels[index], close_empty
            )
        )
        dialog.finished.connect(self._on_gather_dialog_closed)
        self._gather_dialog = dialog
        dialog.open()

    def _on_gather_dialog_closed(self, _result: int = 0) -> None:
        dialog, self._gather_dialog = self._gather_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _gather_all(
        self, target: screens.Monitor, label: str, close_empty: bool
    ) -> None:
        def work() -> tuple[gather.GatherResult, tuple[list[Desktop], list[WindowInfo]]]:
            from activity_capture import current_desktop_guid, desktop_order

            result = gather.gather_all(
                target=target,
                close_empty=close_empty,
                list_windows=lambda: list_open_windows(exclude_pid=os.getpid()),
                desktop_order=desktop_order,
                current_desktop=current_desktop_guid,
                move_to_current=self._manager.gather_windows,
                monitors=screens.list_monitors(),
                move_to_monitor=screens.move_to_monitor,
                on_target=screens.on_monitor,
                remove_desktops=self._manager.remove_desktops,
                sleep=time.sleep,
            )
            return result, self._snapshot(), self._closable()

        def done(outcome: object) -> None:
            result, snapshot, closable = outcome  # type: ignore[misc]
            self._apply_snapshot(snapshot)
            for line in gather.summary_lines(result, label):
                self._append_log(line)
            # Dit venster zelf valt buiten de lijst (eigen proces, net als de
            # switcher); het hoofdvenster gaat wel mee, de switcher niet.
            own = screens.move_to_monitor(
                int(self.winId()), target, screens.list_monitors()
            )
            if own not in (screens.MOVED, screens.ALREADY):
                self._append_log(t("gather.log.own_window", reason=own))
            if (
                result.desktop_failed
                or result.screen_failed
                or result.remove_failed
                or result.close_skipped
            ):
                self._set_chip(
                    t("chip.not_all_moved"), warn=True, detail=gather.explanation(result)
                )
            if closable:
                self._open_cleanup_dialog(closable)

        short = label.split(" · ")[0]
        if close_empty:
            self._append_log(t("gather.log.start_close", screen=short))
        else:
            self._append_log(t("gather.log.start", screen=short))
        self._run_task(work, done, busy_text=t("gather.busy"))

    def _closable(self) -> list[cleanup.ClosableWindow]:
        """Draait in de achtergrondthread: wat mag de app aanbieden om te sluiten?"""
        from parking import window_pid
        from process_info import exe_path, process_table

        return cleanup.closable_windows(
            list_open_windows(exclude_pid=os.getpid()),
            pid_of=window_pid,
            table=process_table(),
            path_of=exe_path,
            own_pid=os.getpid(),
        )

    def _open_cleanup_dialog(self, closable: list[cleanup.ClosableWindow]) -> None:
        if self._cleanup_dialog is not None or self._bundle_dialog is not None:
            return
        dialog = CleanupDialog(closable, parent=self)
        dialog.close_requested.connect(self._close_chosen_windows)
        dialog.finished.connect(self._on_cleanup_dialog_closed)
        worker = PreviewWorker([item.window.hwnd for item in closable], parent=self)
        worker.preview_ready.connect(dialog.set_preview)
        worker.failed.connect(self._on_preview_failed)
        self._cleanup_dialog = dialog
        self._preview_worker = worker
        dialog.open()
        worker.start()

    def _on_cleanup_dialog_closed(self, _result: int = 0) -> None:
        self._stop_previews()
        dialog, self._cleanup_dialog = self._cleanup_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _close_chosen_windows(self, windows: object) -> None:
        handles: dict[int, int] = dict(windows)  # type: ignore[call-overload]
        titles = {hwnd: window_title(hwnd) or str(hwnd) for hwnd in handles}

        def work() -> tuple[list[int], tuple[list[Desktop], list[WindowInfo]]]:
            return close_windows(handles), self._snapshot()

        def done(result: object) -> None:
            still_open, snapshot = result  # type: ignore[misc]
            self._apply_snapshot(snapshot)
            closed = len(handles) - len(still_open)
            self._append_log(t("cleanup.log.done", closed=closed, total=len(handles)))
            for hwnd in still_open:
                self._append_log(t("cleanup.log.still_open", title=titles[hwnd]))
            if still_open:
                self._set_chip(
                    t("chip.not_all_closed"),
                    warn=True,
                    detail=t(
                        "cleanup.still_open",
                        titles=", ".join(titles[hwnd] for hwnd in still_open),
                    ),
                )

        for hwnd in handles:
            self._append_log(t("cleanup.log.closing", title=titles[hwnd]))
        self._run_task(work, done, busy_text=t("cleanup.busy"))

    def _on_pin_clicked(self) -> None:
        window = self._selected_window()
        if window is None:
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.pin_window(window.hwnd)
            return self._snapshot()

        self._append_log(t("log.pin", title=window.title))
        self._run_task(work, self._apply_snapshot)

    def _on_unpin_clicked(self) -> None:
        window = self._selected_window()
        if window is None:
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.unpin_window(window.hwnd)
            return self._snapshot()

        self._append_log(t("log.unpin", title=window.title))
        self._run_task(work, self._apply_snapshot)

    def _on_failed(self, message: str) -> None:
        lowered = message.lower()
        if "virtualdesktop" in lowered or "module" in lowered:
            self._set_chip(t("chip.no_module"), warn=True)
        else:
            self._set_chip(t("chip.error"), warn=True)
        self._append_log(t("log.error", message=message))
        self.summary_label.setText(t("main.aborted"))

    # ------------------------------------------------------------ geheugen

    def _guid_of(self, desktop: Desktop) -> str | None:
        if 0 <= desktop.number < len(self._memory_guids):
            return self._memory_guids[desktop.number]
        return None

    def _memory_text(self, desktop: Desktop) -> str:
        if self._memory is None:
            return ""
        guid = self._guid_of(desktop)
        if guid is None:
            return ""
        return format_bytes(self._memory.per_desktop.get(guid, 0))

    def _start_memory_measure(self) -> None:
        """Meet het geheugen per desktop op de achtergrond, na elke vernieuwing."""
        if self._memory_worker is not None:
            return

        def work():
            from activity_capture import desktop_order
            from parking import window_pid
            from process_info import measure_desktops

            order = desktop_order()
            windows = [
                (window.desktop_guid, window_pid(window.hwnd))
                for window in list_open_windows(exclude_pid=os.getpid())
            ]
            return order, measure_desktops(windows, order)

        worker = TaskWorker(work, parent=self)
        worker.finished_ok.connect(self._on_memory_ok)
        worker.failed.connect(self._on_memory_failed)
        self._memory_worker = worker
        worker.start()

    def _on_memory_ok(self, result: object) -> None:
        self._memory_worker = None
        order, report = result  # type: ignore[misc]
        self._memory_guids = [guid.upper() for guid in order]
        self._memory = report
        names = {
            guid: (desktop.name or t("desktop.fallback", number=desktop.number + 1))
            for guid, desktop in zip(self._memory_guids, self._desktops)
        }
        shared = format_shared(report, names)
        self.shared_memory_label.setText(shared)
        self.shared_memory_label.setVisible(bool(shared))
        self._render_desktops()
        self._render_windows()

    def _on_memory_failed(self, message: str) -> None:
        self._memory_worker = None
        self._memory = None
        self.shared_memory_label.hide()
        self._append_log(t("log.memory_failed", message=message))

    # ------------------------------------------------------------ parkeren

    def _on_park_clicked(self, desktop: Desktop) -> None:
        label = desktop.name or t("desktop.fallback", number=desktop.number + 1)

        def work() -> tuple[str, list[ParkCandidate]]:
            from activity_capture import desktop_order
            from parking import collect_desktop

            order = desktop_order()
            if not 0 <= desktop.number < len(order):
                raise VirtualDesktopError(t("park.desktop_gone"))
            guid = order[desktop.number]
            return guid, collect_desktop(guid)

        def done(result: object) -> None:
            guid, candidates = result  # type: ignore[misc]
            self.summary_label.setText(t("park.counts", count=len(candidates), desktop=label))
            dialog = ParkDialog(
                label, list(candidates), parent=self, memory=self._memory
            )
            dialog.park_requested.connect(
                lambda note: self._park(label, guid, list(candidates), note)
            )
            dialog.finished.connect(self._on_park_dialog_closed)
            self._park_dialog = dialog
            dialog.open()

        self._run_task(work, done, busy_text=t("park.busy_collect", desktop=label))

    def _on_park_dialog_closed(self, _result: int = 0) -> None:
        dialog, self._park_dialog = self._park_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _park(
        self, label: str, guid: str, candidates: list[ParkCandidate], note: str
    ) -> None:
        def work() -> tuple[ParkResult, tuple[list[Desktop], list[WindowInfo]]]:
            from parking import park

            result = park(
                candidates, desktop_name=label, desktop_guid=guid, note=note
            )
            return result, self._snapshot()

        def done(result: object) -> None:
            outcome, snapshot = result  # type: ignore[misc]
            self._apply_snapshot(snapshot)
            closed = len(candidates) - len(outcome.still_open)
            self._append_log(
                t("park.log.done", desktop=label, closed=closed, total=len(candidates))
            )
            self._append_log(t("park.log.saved", path=outcome.parked.path))
            for title in outcome.still_open:
                self._append_log(
                    t("park.log.still_open", title=title)
                )
            if outcome.still_open:
                self._set_chip(t("chip.not_all_closed"), warn=True)

        self._append_log(t("park.log.start", desktop=label, count=len(candidates)))
        self._run_task(work, done, busy_text=t("park.busy", desktop=label))

    # ------------------------------------------------------------ terughalen

    def _on_parked_clicked(self) -> None:
        dialog = ParkedListDialog(list_parked(), parent=self)
        dialog.restore_requested.connect(self._restore)
        dialog.finished.connect(self._on_parked_dialog_closed)
        self._parked_dialog = dialog
        dialog.open()

    def _on_parked_dialog_closed(self, _result: int = 0) -> None:
        dialog, self._parked_dialog = self._parked_dialog, None
        if dialog is not None:
            dialog.deleteLater()

    def _restore(self, parked: object) -> None:
        item: ParkedDesktop = parked  # type: ignore[assignment]
        name = item.desktop_name or t("parked.fallback")

        def work() -> tuple[RestoreResult, tuple[list[Desktop], list[WindowInfo]]]:
            from parking import reopen_all

            target = desktop_with_name(self._manager.list_desktops(), name)
            if target is None:
                self._manager.create_named(name)
                target = desktop_with_name(self._manager.list_desktops(), name)
            if target is not None:
                self._manager.switch_desktop(target)
                # Windows zet nieuwe vensters op de desktop die vooraan staat;
                # geef de wissel even de tijd.
                time.sleep(RESTORE_SWITCH_PAUSE)
            opened, failed = reopen_all(item)
            updated = mark_restored(item, datetime.now().astimezone())
            outcome = RestoreResult(updated, tuple(opened), tuple(failed))
            return outcome, self._snapshot()

        def done(result: object) -> None:
            outcome, snapshot = result  # type: ignore[misc]
            self._apply_snapshot(snapshot)
            self._append_log(
                t("restore.log.done", name=name, count=len(outcome.opened))
            )
            for line in outcome.failed:
                self._append_log(t("restore.log.failed", line=line))
            self._show_restore_dialog(outcome)

        self._append_log(t("restore.log.start", name=name))
        self._run_task(work, done, busy_text=t("restore.busy", name=name))

    def _show_restore_dialog(self, outcome: RestoreResult) -> None:
        dialog = RestoreDialog(outcome)
        dialog.finished.connect(lambda _r, d=dialog: self._forget_restore_dialog(d))
        self._restore_dialogs.append(dialog)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _forget_restore_dialog(self, dialog: RestoreDialog) -> None:
        if dialog in self._restore_dialogs:
            self._restore_dialogs.remove(dialog)
        dialog.deleteLater()

    def _append_log(self, line: str) -> None:
        self.log.append(line)
        append_log_line(line)

    def _start_caption_hook(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        hook = RestoreButtonHook(self._on_restore_right_click)
        if hook.start():
            self._caption_hook = hook
            self._append_log(
                t("log.caption_on")
            )
        else:
            self._append_log(t("log.caption_off"))

    def _stop_caption_hook(self) -> None:
        if self._move_popup is not None:
            self._move_popup.close()
            self._move_popup.deleteLater()
            self._move_popup = None
        if self._caption_hook is None:
            return
        self._caption_hook.stop()
        self._caption_hook = None

    def _on_restore_right_click(self, hwnd: int, x: int, y: int) -> None:
        QTimer.singleShot(0, lambda h=hwnd, px=x, py=y: self._show_move_menu(h, px, py))

    def _show_move_menu(self, hwnd: int, x: int, y: int) -> None:
        title = window_title(hwnd) or t("move.this_window")
        if self._move_popup is not None:
            self._move_popup.close()
            self._move_popup.deleteLater()
            self._move_popup = None
        popup = MoveToDesktopPopup(title, list(self._desktops), parent=self)
        popup.desktop_chosen.connect(
            lambda desktop, handle=hwnd: self._move_hwnd_to(handle, desktop)
        )
        popup.create_requested.connect(
            lambda name, handle=hwnd: self._create_and_move_hwnd(handle, name)
        )
        popup.adjustSize()
        width = max(popup.sizeHint().width(), popup.width(), 268)
        height = max(popup.sizeHint().height(), popup.height(), 1)
        popup.resize(width, height)
        logical_x, logical_y = self._logical_point(hwnd, x, y)
        origin_x, origin_y = place_popup(
            width,
            height,
            screen=self._available_screen_rect(logical_x, logical_y),
            anchor=self._logical_restore_rect(hwnd),
            cursor=(logical_x, logical_y),
        )
        popup.move(origin_x, origin_y)
        self._move_popup = popup
        popup.show()
        popup.raise_()
        popup.name_edit.setFocus()

    def _logical_point(self, hwnd: int, x: int, y: int) -> tuple[int, int]:
        mapped = win32_physical_to_logical(hwnd, x, y)
        if mapped is not None:
            return mapped
        screen = QApplication.primaryScreen()
        dpr = float(screen.devicePixelRatio()) if screen is not None else 1.0
        return scale_physical_to_logical(x, y, dpr)

    def _logical_restore_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        physical = restore_button_screen_rect(hwnd)
        if physical is None:
            return None
        top_left = win32_physical_to_logical(hwnd, physical[0], physical[1])
        bottom_right = win32_physical_to_logical(hwnd, physical[2], physical[3])
        if top_left is not None and bottom_right is not None:
            return top_left[0], top_left[1], bottom_right[0], bottom_right[1]
        screen = QApplication.primaryScreen()
        dpr = float(screen.devicePixelRatio()) if screen is not None else 1.0
        return scale_physical_rect_to_logical(physical, dpr)

    def _available_screen_rect(
        self, logical_x: int, logical_y: int
    ) -> tuple[int, int, int, int]:
        screen = QApplication.screenAt(QPoint(logical_x, logical_y))
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return (0, 0, 1920, 1080)
        geo = screen.availableGeometry()
        return (geo.x(), geo.y(), geo.x() + geo.width(), geo.y() + geo.height())

    def _create_and_move_hwnd(self, hwnd: int, raw_name: str) -> None:
        resolved = resolve_move_target_name(raw_name, self._desktops)
        if resolved is None:
            return
        name, existing = resolved
        if existing is not None:
            self._move_hwnd_to(hwnd, existing)
            return

        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.create_named(name)
            desktops = self._manager.list_desktops()
            target = desktop_with_name(desktops, name)
            if target is None:
                raise VirtualDesktopError(
                    t("new.not_found", name=name)
                )
            self._manager.move_window(hwnd, target)
            return self._snapshot()

        title = window_title(hwnd) or str(hwnd)
        self._append_log(t("log.create", name=name))
        self._append_log(f"{title} → {name}")
        self._run_task(work, self._apply_snapshot)

    def _move_hwnd_to(self, hwnd: int, desktop: Desktop) -> None:
        def work() -> tuple[list[Desktop], list[WindowInfo]]:
            self._manager.move_window(hwnd, desktop)
            return self._snapshot()

        title = window_title(hwnd) or str(hwnd)
        self._append_log(f"{title} → {desktop.name or desktop.number}")
        self._run_task(work, self._apply_snapshot)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_button.setEnabled(False)
            self.tray_button.setToolTip(t("tray.unavailable"))
            return
        self._tray = QSystemTrayIcon(_tray_icon(), self)
        self._tray.setToolTip(t("app.name"))
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()
        self._rebuild_tray_menu()

    def _setup_switcher(self) -> None:
        # Het hoofdvenster als eigenaar houdt de switcher uit de taakbalk
        # zonder WS_EX_TOOLWINDOW, dat het vastpinnen onmogelijk maakte.
        bar = DesktopSwitcherBar(self)
        bar.desktop_chosen.connect(self._switch_desktop)
        bar.closed_by_user.connect(self._on_switcher_closed)
        bar.moved_by_user.connect(self._on_switcher_moved)
        saved = load_switcher_position(self._config_path)
        if saved is not None:
            bar.move(saved[0], saved[1])
            self._switcher_placed = True
        self._switcher = bar
        bar.show()
        if saved is None:
            self._place_switcher_default()
            self._switcher_placed = False
        self._sync_switcher_toggle()
        QTimer.singleShot(0, self._pin_switcher)
        self._start_switcher_poll()

    def _start_activity_tracking(self) -> None:
        """Meet doorlopend hoeveel tijd er op welke desktop gaat.

        Los van _poll_desktops: die stopt zodra de switcher verborgen is. Deze
        lus leest het register en user32 rechtstreeks, wat goedkoop genoeg is
        om altijd te draaien, ook wanneer de app in het systeemvak zit.
        """
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if self._activity_tracker is None:
            self._activity_tracker = Tracker(interval=ACTIVITY_INTERVAL)
            self._memory_question_last = opruimen.last_question()
        if self._activity_timer is None:
            timer = QTimer(self)
            timer.setInterval(ACTIVITY_INTERVAL * 1000)
            timer.timeout.connect(self._activity_tick)
            self._activity_timer = timer
        self._activity_timer.start()
        # Meteen één meting, zodat een sessie bij het opstarten begint en niet
        # pas een interval later.
        self._activity_tick()

    def _stop_activity_tracking(self) -> None:
        if self._activity_timer is not None:
            self._activity_timer.stop()

    def _activity_tick(self) -> None:
        if self._activity_tracker is not None:
            record = self._activity_tracker.sample()
            if record is not None:
                self._check_memory_pressure(record.get("commit"))

    # ------------------------------------------------------------ mag dit dicht?

    CPU_MIN_SECONDS = 50
    CPU_MAX_SECONDS = 15 * 60

    def _check_memory_pressure(
        self, percent: object, *, now: datetime | None = None, clock=time.monotonic, snapshot=None
    ) -> None:
        """Boven 85 % commit: zoek op de achtergrond wat dicht kan.

        Eerst één tik CPU-tijden verzamelen, de volgende tik pas zoeken: zonder
        twee metingen valt "bijna geen CPU" niet te zeggen.
        """
        moment = now or datetime.now().astimezone()
        value = percent if isinstance(percent, (int, float)) else None
        if not opruimen.should_ask(value, self._memory_question_last, moment):
            if value is None or value < opruimen.THRESHOLD:
                self._cpu_snapshot = None
            return
        if self._memory_question_worker is not None:
            return
        if self._memory_question is not None and self._memory_question.isVisible():
            return
        tick = clock()
        if self._cpu_snapshot is None or tick - self._cpu_snapshot[0] > self.CPU_MAX_SECONDS:
            try:
                times = (snapshot or opruimen.cpu_snapshot)()
            except Exception as error:  # noqa: BLE001 — meten mag niets breken
                self._append_log(t("log.cpu_failed", error=error))
                return
            self._cpu_snapshot = (tick, times)
            return
        taken, before = self._cpu_snapshot
        seconds = tick - taken
        if seconds < self.CPU_MIN_SECONDS:
            return
        self._cpu_snapshot = None
        own_pid = os.getpid()
        worker = TaskWorker(
            lambda: opruimen.survey(
                own_pid=own_pid, cpu_before=before, cpu_seconds=seconds
            ),
            parent=self,
        )
        worker.finished_ok.connect(self._on_memory_question_ok)
        worker.failed.connect(self._on_memory_question_failed)
        self._memory_question_worker = worker
        worker.start()

    def _on_memory_question_ok(self, result: object) -> None:
        self._memory_question_worker = None
        survey: Survey = result  # type: ignore[assignment]
        self._memory_question_last = survey.moment
        record = opruimen.question_record(survey)
        if not survey.worth_asking:
            # Wel loggen, zodat de tracker ziet dat er druk was zonder kandidaat.
            record["soort"] = "druk"
            opruimen.append_log(record)
            self._append_log(
                t("question.log.nothing", percent=survey.percent)
            )
            return
        opruimen.append_log(record)
        self._append_log(
            t("question.log.found", percent=survey.percent, count=len(survey.candidates))
        )
        self._show_memory_question(survey)

    def _on_memory_question_failed(self, message: str) -> None:
        self._memory_question_worker = None
        # Niet elke minuut opnieuw proberen.
        self._memory_question_last = datetime.now().astimezone()
        self._append_log(t("question.log.failed", message=message))

    def _show_memory_question(self, survey: Survey) -> None:
        if self._memory_question is not None:
            self._memory_question.close()
        popup = MemoryQuestion(survey)
        popup.answered.connect(self._on_memory_answer)
        popup.show_requested.connect(self._show_from_question)
        popup.dismissed.connect(self._on_memory_question_dismissed)
        self._memory_question = popup
        popup.place_bottom_right()
        popup.show()

    def _on_memory_answer(self, candidate: object, choice: str) -> None:
        item: Candidate = candidate  # type: ignore[assignment]
        moment = datetime.now().astimezone()
        opruimen.append_log(opruimen.answer_record(moment, item, choice))
        self._append_log(
            t("question.log.answer", label=item.label, choice=choice_text(choice))
        )
        if choice == opruimen.PARK:
            self._park_from_question(item)
        elif choice == opruimen.CLOSE:
            self._close_from_question(item)

    def _on_memory_question_dismissed(self, left: list) -> None:
        moment = datetime.now().astimezone()
        for item in left:
            opruimen.append_log(opruimen.answer_record(moment, item, opruimen.IGNORED))
        popup, self._memory_question = self._memory_question, None
        if popup is not None:
            popup.deleteLater()

    def _park_from_question(self, item: Candidate) -> None:
        """Dezelfde weg als de knop Parkeren: eerst de zin als geheugensteun."""
        from activity_capture import desktop_order

        order = [guid.upper() for guid in desktop_order()]
        if item.guid not in order:
            self._append_log(t("question.log.gone", label=item.label))
            return
        self._restore_from_tray()
        self._on_park_clicked(
            Desktop(number=order.index(item.guid), name=item.label, visible=False)
        )

    def _show_from_question(self, item: Candidate, *, show=None) -> None:
        """Haal de app naar voren. Geen antwoord: de vraag blijft open."""
        from parking import show_window

        shown = (show or show_window)(dict(zip(item.hwnds, item.owners, strict=True)))
        if shown:
            self._append_log(t("question.log.shown", label=item.label))
        else:
            self._append_log(t("question.log.not_shown", label=item.label))
        if not shown and self._memory_question is not None:
            self._memory_question.mark_not_shown(item)

    def _close_from_question(self, item: Candidate, *, close=None) -> None:
        """WM_CLOSE naar elk venster van de app, zoals het kruisje."""
        from parking import close_windows

        closer = close or close_windows
        windows = dict(zip(item.hwnds, item.owners, strict=True))
        worker = TaskWorker(lambda: closer(windows), parent=self)

        def done(result: object) -> None:
            still_open = len(result)  # type: ignore[arg-type]
            opruimen.append_log(
                opruimen.result_record(datetime.now().astimezone(), item, still_open)
            )
            if still_open:
                self._append_log(
                    t("question.log.still_open", label=item.label, count=still_open)
                )
            else:
                self._append_log(t("question.log.closed", label=item.label))

        worker.finished_ok.connect(done)
        worker.failed.connect(
            lambda message: self._append_log(t(
                "question.log.not_closed",
                label=item.label,
                message=message,
            ))
        )
        worker.start()

    def _start_switcher_poll(self) -> None:
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if self._switcher_timer is None:
            timer = QTimer(self)
            timer.setInterval(2500)
            timer.timeout.connect(self._poll_desktops)
            self._switcher_timer = timer
        self._switcher_timer.start()

    def _stop_switcher_poll(self) -> None:
        if self._switcher_timer is not None:
            self._switcher_timer.stop()

    def _poll_desktops(self) -> None:
        if self._task_in_flight():
            return
        if self._switcher is None or not self._switcher.isVisible():
            return

        poller = TaskWorker(self._manager.poll_desktops, parent=self)
        poller.finished_ok.connect(self._on_poll_ok)
        poller.failed.connect(self._on_poll_failed)
        self._switcher_poll_worker = poller
        poller.start()

    def _on_poll_ok(self, desktops: object) -> None:
        worker = self._switcher_poll_worker
        if worker is not None:
            self._detach_worker(worker)
        try:
            self._apply_desktops_only(desktops)
        finally:
            self._switcher_poll_worker = None
            self._pin_switcher()

    def _on_poll_failed(self, _message: str) -> None:
        worker = self._switcher_poll_worker
        if worker is not None:
            self._detach_worker(worker)
        self._switcher_poll_worker = None

    def _apply_desktops_only(self, desktops: object) -> None:
        items = list(desktops)  # type: ignore[arg-type]
        if items == self._desktops:
            return
        self._desktops = items
        current = next((item for item in self._desktops if item.visible), None)
        numbers = {item.number for item in self._desktops}
        if self._selected_number not in numbers:
            self._selected_number = current.number if current else None
        if current:
            self._set_chip(current.name or t("desktop.fallback", number=current.number))
        elif not self._desktops:
            self._set_chip(t("chip.no_desktop"), warn=True)
        self._render_desktops()
        self._rebuild_tray_menu()
        self._sync_window_actions()
        self._sync_switcher()

    def _sync_switcher(self) -> None:
        if self._switcher is None:
            return
        self._switcher.set_desktops(self._desktops)
        if not self._switcher_placed:
            self._place_switcher_default()

    def _place_switcher_default(self) -> None:
        if self._switcher is None:
            return
        self._switcher.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is None:
            bounds = (0, 0, 1920, 1080)
        else:
            geo = screen.availableGeometry()
            bounds = (geo.x(), geo.y(), geo.x() + geo.width(), geo.y() + geo.height())
            self._switcher.setMaximumWidth(max(int(geo.width() * 0.7), 240))
        origin = default_switcher_origin(
            self._switcher.width(),
            self._switcher.height(),
            screen=bounds,
        )
        self._switcher.move(*origin)
        self._switcher_placed = True

    def _toggle_switcher(self, *_args) -> None:
        if self._switcher is None:
            return
        if self._switcher.isVisible():
            self._hide_switcher()
        else:
            self._show_switcher()

    def _hide_switcher(self) -> None:
        if self._switcher is None:
            return
        self._switcher_pinned_hwnd = None
        self._stop_switcher_poll()
        self._switcher.hide()
        self._sync_switcher_toggle()

    def _show_switcher(self) -> None:
        if self._switcher is None:
            return
        self._switcher.show()
        self._switcher.raise_()
        self._pin_switcher()
        self._start_switcher_poll()
        self._sync_switcher_toggle()

    def _on_switcher_closed(self) -> None:
        self._switcher_pinned_hwnd = None
        self._stop_switcher_poll()
        self._sync_switcher_toggle()

    def _sync_switcher_toggle(self) -> None:
        visible = self._switcher is not None and self._switcher.isVisible()
        self.switcher_button.setText(
            t("switcher.hide") if visible else t("switcher.show")
        )
        self._rebuild_tray_menu()

    def _on_switcher_moved(self, x: int, y: int) -> None:
        if self._switcher is None:
            return
        origin = place_popup(
            self._switcher.width(),
            self._switcher.height(),
            screen=self._available_screen_rect(x, y),
            cursor=(x, y),
        )
        if origin != (x, y):
            self._switcher.move(*origin)
        self._switcher_placed = True
        try:
            save_switcher_position(origin[0], origin[1], self._config_path)
        except OSError as error:
            self._append_log(t("switcher.log.not_saved", error=error))

    def _pin_switcher(self) -> None:
        if self._switcher is None or not self._switcher.isVisible():
            return
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        hwnd = int(self._switcher.winId())
        if hwnd == 0 or hwnd == self._switcher_pinned_hwnd:
            return
        if hwnd in self._switcher_unpinnable:
            return
        if self._task_in_flight():
            return

        def work() -> int:
            self._manager.pin_window(hwnd)
            return hwnd

        pinner = TaskWorker(work, parent=self)
        pinner.finished_ok.connect(self._on_switcher_pinned)
        pinner.failed.connect(self._on_switcher_pin_failed)
        self._switcher_pin_worker = pinner
        pinner.start()

    def _on_switcher_pinned(self, hwnd: object) -> None:
        worker = self._switcher_pin_worker
        if worker is not None:
            self._detach_worker(worker)
        first = self._switcher_pinned_hwnd is None
        self._switcher_pinned_hwnd = int(hwnd)  # type: ignore[arg-type]
        self._switcher_pin_worker = None
        if first:
            self._append_log(t("switcher.log.pinned"))

    def _on_switcher_pin_failed(self, message: str) -> None:
        worker = self._switcher_pin_worker
        if worker is not None:
            self._detach_worker(worker)
        self._switcher_pin_worker = None
        hwnd = int(self._switcher.winId()) if self._switcher is not None else 0
        first = hwnd not in self._switcher_unpinnable
        if hwnd:
            # Blijven proberen kost elke poll een PowerShell-aanroep en
            # verhongert de gebruikersacties, dus onthouden we het handle.
            self._switcher_unpinnable.add(hwnd)
        if first:
            self._append_log(t("switcher.log.pin_failed", message=message))
            self._append_log(
                t("switcher.log.stays")
            )

    def _stop_switcher(self) -> None:
        self._stop_switcher_poll()
        self._switcher_timer = None
        if self._switcher is not None:
            self._switcher.blockSignals(True)
            self._switcher.hide()
            self._switcher.deleteLater()
            self._switcher = None

    def _teardown(self) -> None:
        self._stop_caption_hook()
        self._stop_switcher_poll()
        self._stop_activity_tracking()
        self._stop_previews()
        # Eerst PowerShell stoppen: wat een worker ophoudt, is bijna altijd een
        # PowerShell-aanroep, en die krijgt zo meteen een fout in plaats van
        # tot zijn time-out door te lopen.
        self._manager.close()
        for dialog in self._restore_dialogs:
            dialog.close()
        self._restore_dialogs.clear()
        if self._memory_question is not None:
            self._memory_question.close()
        for attr in (
            "_worker",
            "_switcher_poll_worker",
            "_switcher_pin_worker",
            "_memory_worker",
            "_memory_question_worker",
        ):
            worker = getattr(self, attr)
            setattr(self, attr, None)
            if worker is None:
                continue
            try:
                self._detach_worker(worker)
            except RuntimeError:
                # Al opgeruimd via finished; niets meer te doen.
                pass
        # Op elke worker onder dit venster wachten, niet alleen op die in de
        # attributen hierboven: _on_task_ok laat zijn verwijzing al los terwijl
        # de thread nog loopt. Bij het afsluiten draait de lus niet meer, dus
        # finished kan het opruimen niet meer bezorgen. Een QThread die nog
        # draait als Qt het venster afbreekt, laat het proces crashen
        # (0xC0000409).
        self._wait_for_workers(TEARDOWN_WAIT_MS)
        self._pending_on_ok = None
        self._set_busy(False)
        self._stop_switcher()

    def _wait_for_workers(self, budget_ms: int) -> None:
        deadline = time.monotonic() + budget_ms / 1000
        for worker in self.findChildren(TaskWorker):
            remaining = max(int((deadline - time.monotonic()) * 1000), 0)
            try:
                if worker.isRunning() and not worker.wait(remaining):
                    self._append_log(
                        t("log.worker_busy", seconds=budget_ms // 1000)
                    )
            except RuntimeError:
                pass

    def _rebuild_tray_menu(self) -> None:
        if self._tray is None:
            return
        menu = QMenu(self)
        # Grijs en niet aanklikbaar: enkel om te zien welke build er draait.
        version_action = QAction(t("tray.version", version=version_label()), self)
        version_action.setEnabled(False)
        menu.addAction(version_action)
        menu.addSeparator()
        show_action = QAction(t("tray.show"), self)
        show_action.triggered.connect(self._restore_from_tray)
        menu.addAction(show_action)
        if self._switcher is not None:
            switcher_action = QAction(t("tray.switcher"), self)
            switcher_action.setCheckable(True)
            switcher_action.setChecked(self._switcher.isVisible())
            switcher_action.triggered.connect(self._toggle_switcher)
            menu.addAction(switcher_action)
        if self._desktops:
            menu.addSeparator()
            for desktop in self._desktops:
                label = desktop.name or t("desktop.fallback", number=desktop.number)
                action = QAction(label, self)
                action.setCheckable(True)
                action.setChecked(desktop.visible)
                action.triggered.connect(bind_desktop(self._switch_desktop, desktop))
                menu.addAction(action)
        menu.addSeparator()
        ensure_action = QAction(t("layout.apply"), self)
        ensure_action.triggered.connect(self._on_ensure_clicked)
        menu.addAction(ensure_action)
        menu.addMenu(self._language_menu(menu))
        quit_action = QAction(t("tray.quit"), self)
        quit_action.triggered.connect(self._quit_from_tray)
        menu.addAction(quit_action)
        self._tray.setContextMenu(menu)

    def _language_menu(self, parent: QWidget) -> QMenu:
        """Elke taal in haar eigen naam, zodat je de jouwe altijd herkent."""
        menu = QMenu(t("language.title"), parent)
        chosen = texts.saved_language()
        choices = [("", t("language.auto"))]
        choices += [
            (code, texts.load(code)["language.name"]) for code in texts.available()
        ]
        for code, name in choices:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(code == chosen)
            action.triggered.connect(
                lambda _checked=False, value=code: self._set_language(value)
            )
        return menu

    def _set_language(self, language: str) -> None:
        try:
            save_language(language, self._config_path)
        except OSError as error:
            self._append_log(t("log.error", message=error))
            return
        self._rebuild_tray_menu()
        QMessageBox.information(self, t("language.title"), t("language.restart"))

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._restore_from_tray()

    def _hide_to_tray(self) -> None:
        if self._tray is None:
            return
        self.hide()
        self._tray.showMessage(
            t("app.name"),
            t("tray.running"),
            QSystemTrayIcon.MessageIcon.Information,
            2500,
        )

    def _restore_from_tray(self) -> None:
        # show() alleen haalt een geminimaliseerd venster niet terug.
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _quit_from_tray(self) -> None:
        self._teardown()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt API
        if self._tray is not None:
            event.ignore()
            self._hide_to_tray()
            return
        self._teardown()
        QApplication.quit()
        super().closeEvent(event)


def apply_light_palette(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    ink = QColor("#1e2a24")
    palette.setColor(QPalette.ColorRole.Window, QColor("#f3f5f2"))
    palette.setColor(QPalette.ColorRole.WindowText, ink)
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, ink)
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, ink)
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#1f7a63"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)


# Hoe vaak de app kijkt of ze een tweede keer gestart werd.
SECOND_START_POLL_MS = 250


def warn_not_responding() -> None:
    QMessageBox.warning(
        None,
        t("app.name"),
        t("app.not_responding"),
    )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(t("app.name"))
    app.setQuitOnLastWindowClosed(False)
    apply_light_palette(app)
    instance = SingleInstance()
    outcome = instance.claim()
    if outcome == SHOWN:
        return 0
    if outcome == SILENT:
        warn_not_responding()
        return 1
    window = DesktopWindow()

    def show_when_asked() -> None:
        if instance.show_requested():
            window._restore_from_tray()
            window._append_log(t("log.second_start"))

    # Geen QWinEventNotifier: PySide6 6.11 neemt een Windows-handvat niet aan.
    second_start = QTimer()
    second_start.setInterval(SECOND_START_POLL_MS)
    second_start.timeout.connect(show_when_asked)
    second_start.start()
    app.aboutToQuit.connect(window._teardown)
    window.show()
    window.refresh()
    return app.exec()


if __name__ == "__main__":
    from gui_launch import maybe_detach_and_exit, run_with_crash_log

    if maybe_detach_and_exit():
        raise SystemExit(0)
    raise SystemExit(run_with_crash_log(main))
