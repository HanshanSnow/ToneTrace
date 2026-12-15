"""Shared Qt controls for ToneTrace."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView,QApplication,QFrame,QHBoxLayout,QLabel,
    QMessageBox,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout)
from ui_style import icon


def label(text, style=''):
    v = QLabel(text)
    v.setTextFormat(Qt.PlainText)
    v.setObjectName(style)
    return v


def button(text, callback, glyph=None, style='', tip=''):
    b = QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph,'white' if style=='primary' else '#303030'))
        b.setIconSize(QSize(17,17))
        if text:
            b.setText('  '+text)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    b.clicked.connect(lambda checked=False: callback())
    return b


def stack(widget=None, pad=0, gap=0, horizontal=False):
    lay = (QHBoxLayout if horizontal else QVBoxLayout)(widget)
    lay.setContentsMargins(*([pad]*4 if isinstance(pad,int) else pad))
    lay.setSpacing(gap)
    return lay


def bar(gap=8):
    return stack(gap=gap,horizontal=True)


def rule():
    line = QFrame()
    line.setObjectName('rule')
    return line


def table(names):
    w = QTableWidget(0,len(names))
    w.setHorizontalHeaderLabels(names)
    w.verticalHeader().hide()
    w.verticalHeader().setDefaultSectionSize(36)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.setShowGrid(False)
    w.setWordWrap(False)
    w.setTextElideMode(Qt.ElideMiddle)
    w.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    w.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    w.horizontalHeader().setMinimumSectionSize(40)
    return w


def item(text,tip=''):
    obj = QTableWidgetItem(str(text))
    obj.setToolTip(tip or str(text))
    return obj


def open_path(path, host):
    if not path or not Path(path).exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(host,'无法打开','文件可能已移动，或系统没有关联的阅读器。')


def center_dialog(dialog):
    """Center the dialog over its actual owner, respecting the current monitor."""
    parent = dialog.parentWidget()
    frame = dialog.frameGeometry()
    rect = parent.screen().availableGeometry()
    frame.moveCenter(parent.frameGeometry().center())
    frame.moveLeft(max(rect.left(), min(frame.left(), rect.right()-frame.width()+1)))
    frame.moveTop(max(rect.top(), min(frame.top(), rect.bottom()-frame.height()+1)))
    dialog.move(frame.topLeft())
