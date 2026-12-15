"""Desktop appearance: native widgets, understated palette, scalable line icons."""
from PySide6.QtCore import Qt, QSize, QRectF, QPointF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPen
from PySide6.QtSvg import QSvgRenderer

PATHS = {
    'braces': '<path d="M9 3H7a2 2 0 0 0-2 2v4q0 3-3 3 3 0 3 3v4a2 2 0 0 0 2 2h2M15 3h2a2 2 0 0 1 2 2v4q0 3 3 3-3 0-3 3v4a2 2 0 0 1-2 2h-2"/>',
    'plus': '<path d="M5 12h14M12 5v14"/>',
    'folder': '<path d="M3 7V5a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v2H6L2.5 19V7M3 19h16l3-9"/>',
    'archive': '<path d="M4 8h16v12H4zM3 4h18v4H3zM10 12h4"/>',
    'check': '<path d="m4 12 5 5L20 6"/>',
    'close': '<path d="m6 6 12 12M18 6 6 18"/>',
    'trash': '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/>',
    'help': '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 2.82Q12 12.5 12 14M12 17h.01"/>',
    'arrow': '<path d="M4 12h16M14 6l6 6-6 6"/>',
    'ext': '<path d="M14 4h6v6M20 4 9 15M9 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-4"/>',
    'pdf': '<path d="M6 3h8l5 5v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM14 3v6h5M8 13h8M8 17h6"/>',
    'wave': '<path d="M2 10v4M6 6v12M10 3v18M14 8v8M18 5v14M22 10v4"/>',
    'table': '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 9v11"/>',
    'mic': '<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/>',
    'edit': '<path d="M4 20l1-5L17 3l4 4L9 19zM14 6l4 4"/>',
    'sliders': '<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/>',
    'clock': '<path d="M3 5v5h5M3 10a9 9 0 1 1 1.5 7M12 7v5l3 2"/>',
    'upload': '<path d="M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
    'new': '<path d="M20 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h5M16 5l3 3M9 15l1-4 9-9 3 3-9 9z"/>',
    'lock': '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
}


def icon(name, color='#292929', size=18):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'
           + PATHS[name] + '</svg>')
    pix = QPixmap(size*3,size*3)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(3)
    return QIcon(pix)


def logo(size=36):
    pix = QPixmap(size*3,size*3)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size*3/36,size*3/36)
    painter.setBrush(QColor('#181818'))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(QRectF(0,0,36,36),10,10)
    painter.setPen(QPen(QColor('#FFFFFF'),2.35,Qt.SolidLine,Qt.RoundCap))
    for i,h in enumerate((2.5,6,10,4.25,7.25,2.5)):
        x = 7.5 + 4.2*i
        painter.drawLine(QPointF(x,18-h),QPointF(x,18+h))
    painter.end()
    pix.setDevicePixelRatio(3)
    return pix


def audio_art():
    svg = '''<svg viewBox="0 0 96 72" xmlns="http://www.w3.org/2000/svg" width="96" height="72">
    <g stroke-linejoin="round" stroke-linecap="round">
    <rect x="18" y="11" width="42" height="50" rx="8" fill="#f0f0ee" stroke="#cececc" transform="rotate(-15 39 36)"/>
    <rect x="39" y="10" width="42" height="50" rx="8" fill="#f4f4f3" stroke="#cececc" transform="rotate(14 60 35)"/>
    <rect x="26" y="9" width="45" height="55" rx="9" fill="#ddd" opacity=".55"/>
    <path d="M35 6h22l14 14v32q0 9-9 9H35q-9 0-9-9V15q0-9 9-9Z" fill="white" stroke="#aaa" stroke-width="1.4"/>
    <path d="M57 6v8q0 6 6 6h8" fill="#fafafa" stroke="#aaa" stroke-width="1.4"/>
    <path d="M36 35v5m5-9v14m5-21v26m5-17v10m5-15v18m5-11v5" stroke="#222" stroke-width="2.6"/></g></svg>'''
    pix = QPixmap(288,216)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    pix.setDevicePixelRatio(3)
    return pix


STYLE = '''
QWidget {font: 14px 'Microsoft YaHei UI'; color: #202020;}
QMainWindow, QDialog, QStackedWidget, QWidget#main {background:#fff;}
QWidget#rail {background:#f7f7f6; border-right:1px solid #e9e9e7;}
QLabel {background:transparent;}
QLabel#brand {font: 600 18px 'Segoe UI';}
QLabel#title {font-size:21px;font-weight:600;}
QLabel#section {font-size:15px;font-weight:600;}
QLabel#hero {font-size:18px;font-weight:600;}
QLabel#sub {font-size:13px;color:#727272;}
QLabel#micro {font-size:12px;color:#777;}
QLabel#mono {font:13px 'Consolas';color:#656565;}
QLabel#small {font-size:13px;}
QLabel#issue {font-size:13px;color:#91420b;}
QLabel#done {color:#15684f; font-size:13px;}
QFrame#rule {background:#e9e9e7;max-height:1px;min-height:1px;border:none;}
QPushButton {background:white;border:1px solid #dededc;border-radius:9px;padding:7px 14px;font-size:13px;min-height:19px;}
QPushButton:hover {background:#f5f5f4; border-color:#cacac8;}
QPushButton:pressed {background:#e9e9e8;}
QPushButton:disabled {color:#aaa;}
QPushButton#primary {background:#181818;border:1px solid #181818;color:white;font-weight:600;}
QPushButton#primary:hover {background:#353535;}
QPushButton#primary:disabled {background:#bdbdbb;border-color:#bdbdbb;color:#fff;}
QPushButton#nav {background:transparent; text-align:left; padding:9px 12px; border:none; border-radius:9px;font-size:14px;}
QPushButton#nav:hover, QPushButton#soft:hover, QPushButton#tool:hover {background:#eeeeec;color:#151515;}
QPushButton#nav:checked {background:#e9e9e7;color:#111; font-weight:600;}
QPushButton#soft, QPushButton#tool {background:transparent;color:#595959;border:none;padding:5px 7px;}
QPushButton#tool {padding:4px;border-radius:6px;}
QPushButton#attachment {text-align:left; padding:10px 13px;}
QPushButton:focus {border-color:#777;}
QWidget#filenamePreview {background:#f7f7f6; border-radius:10px;}
QLineEdit#template {font:16px 'Consolas'; min-height:27px;}
QWidget#drop {background:#fcfcfb; border:1px dashed #c9c9c6; border-radius:16px;}
QWidget#drop[active="true"] {background:#f1f5f4; border:2px dashed #525c57;}
QLineEdit, QSpinBox, QDoubleSpinBox, QDateEdit {background:#fff; border:1px solid #dededc; border-radius:8px; padding:6px 10px; min-height:21px; selection-background-color:#d9e5f7;selection-color:#111;}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus {border-color:#777;}
QDateEdit::drop-down {width:24px;}
QCalendarWidget QWidget {alternate-background-color:#f4f4f4;}
QCalendarWidget QToolButton {color:#222; background:#f0f0f0;}
QTabWidget::pane {border:0; border-top:1px solid #e6e6e4; background:#fff;}
QTabBar::tab {padding:9px 16px; border:0; border-bottom:2px solid transparent; color:#676767; background:white;}
QTabBar::tab:selected {border-bottom:2px solid #202020; color:#171717; font-weight:600;}
QComboBox {padding:6px 10px; background:#fff; border:1px solid #dededc; border-radius:8px; min-height:19px; font-size:13px;}
QComboBox::drop-down {width:23px;}
QComboBox QAbstractItemView {padding:4px;selection-background-color:#ededeb;selection-color:#181818; background:white;}
QComboBox#profile {font-size:14px;font-weight:600;}
QScrollArea {border:none; background:white;}
QTableWidget QLineEdit {padding:0 2px; border:1px solid #aaa; border-radius:3px;}
QTableWidget QComboBox {padding:2px 6px; border:0;}
QCheckBox {font-size:13px;spacing:7px;}
QCheckBox::indicator {width:14px;height:14px;border:1px solid #bababa;background:#fff;border-radius:4px;}
QCheckBox::indicator:checked {background:#1c1c1c;border:2px solid #1c1c1c;}
QTableWidget {font-size:13px;border:1px solid #e5e5e5;border-radius:10px;outline:none;gridline-color: #efefef;selection-background-color:#e6eeff;selection-color:#151515; background:white;}
QTableWidget::item {padding:4px 6px;border-bottom:1px solid #f1f1f1;}
QHeaderView::section {background:#f8f8f7;border:0;border-bottom:1px solid #e8e8e6;color:#606060;font-size:12px;padding:7px 4px;}
QScrollBar:vertical {width:9px; background:transparent; margin:0;}
QScrollBar:horizontal {height:9px; background:transparent; margin:0;}
QScrollBar::handle {background:#d0d0ce; border-radius:4px;min-height:24px;min-width:24px;}
QScrollBar::add-line,QScrollBar::sub-line {height:0;width:0;}
QScrollBar::add-page,QScrollBar::sub-page {background:transparent;}
QToolTip {color:#181818;background:white;border:1px solid #d0d0d0;padding:4px;}
QProgressBar {border:none; background:#eee;max-height:3px; min-height:3px;}
QProgressBar::chunk {background:#252525;}
QTextBrowser {border:none;background:white;}
'''
